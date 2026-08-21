import json
import boto3
import uuid
import logging
import sys
import re
from datetime import datetime, timezone

logger = logging.getLogger()
logger.setLevel(logging.INFO)
logging.basicConfig(stream=sys.stdout, force=True)

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('support-tickets')

VALID_CATEGORIES = ["Order Issue", "Billing", "Account", "Product Question", "Other"]
VALID_PRIORITIES = ["Low", "Normal", "High"]

def redact_pii(text):
    if not isinstance(text, str):
        text = json.dumps(text)
    text = re.sub(r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}', '[EMAIL]', text)
    text = re.sub(r'(\+?1?\s?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}', '[PHONE]', text)
    text = re.sub(r'\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b', '[CREDIT_CARD]', text)
    text = re.sub(r'\b\d{3}-\d{2}-\d{4}\b', '[SSN]', text)
    return text

def lambda_handler(event, context):
    print("INCOMING_EVENT: " + redact_pii(json.dumps(event)))

    try:
        param_dict = {}
        if isinstance(event.get('parameters'), list):
            param_dict = {p['name']: p['value'] for p in event['parameters']}
        elif 'body' in event and isinstance(event['body'], str):
            param_dict = json.loads(event.get('body') or '{}')
        else:
            param_dict = event

        session_attributes = event.get('sessionAttributes', {})
        authenticated_user = session_attributes.get('user_id') or session_attributes.get('user_email')
        authenticated_user_id = session_attributes.get('authenticated_user_id', 'UNKNOWN')
        pool = session_attributes.get('pool', 'UNKNOWN')

        claims = event.get('requestContext', {}).get('authorizer', {}).get('jwt', {}).get('claims', {})
        caller_email = claims.get('email')

        target_user = param_dict.get('user_id')
        user_id = authenticated_user or caller_email or target_user or "cust_102"

        subject = param_dict.get('subject') or param_dict.get('topic')
        description = param_dict.get('description')
        related_order_id = param_dict.get('related_order_id') or param_dict.get('order_id')

        print(json.dumps({
            "audit": True,
            "tool": "create-support-ticket",
            "authenticated_identity": authenticated_user_id,
            "pool": pool,
            "claimed_user_id": target_user,
            "resolved_user_id": user_id,
            "identity_match": authenticated_user_id == target_user,
            "topic": redact_pii(str(subject or '')),
            "order_id": related_order_id,
            "source": "AgentCore/CustomerKbGateway",
            "lambda_request_id": context.aws_request_id
        }))

        if authenticated_user and target_user and authenticated_user != target_user:
            print(json.dumps({
                "audit": True,
                "security_event": "CROSS_USER_ATTEMPT",
                "authenticated_user": authenticated_user,
                "target_user": target_user,
                "tool": "create-support-ticket",
                "lambda_request_id": context.aws_request_id
            }))
            response_data = {"status": "unauthorized", "message": f"User '{authenticated_user}' is not authorized to create tickets for '{target_user}'."}
            if 'actionGroup' in event or 'parameters' in event:
                return {"messageVersion": "1.0", "response": {"actionGroup": event.get('actionGroup', ''), "function": event.get('function', ''), "functionResponse": {"responseBody": {"TEXT": {"body": json.dumps(response_data)}}}}}
            return {'statusCode': 403, 'headers': {'Content-Type': 'application/json'}, 'body': json.dumps(response_data)}

        category = param_dict.get('category', 'Order Issue')
        priority = param_dict.get('priority', 'Normal')
        if category not in VALID_CATEGORIES:
            category = "Order Issue"
        if priority not in VALID_PRIORITIES:
            priority = 'Normal'

        ticket_id = f"TICKET-2026-{uuid.uuid4().hex[:6].upper()}"
        created_at = datetime.now(timezone.utc).isoformat()

        item = {
            'ticket_id': ticket_id,
            'user_id': str(user_id),
            'subject': str(subject or 'Support Issue'),
            'description': str(description or 'No description provided'),
            'category': category,
            'priority': priority,
            'status': 'Open',
            'created_at': created_at
        }
        if related_order_id:
            item['related_order_id'] = str(related_order_id)

        table.put_item(Item=item)

        print(json.dumps({
            "audit": True,
            "tool": "create-support-ticket",
            "action": "TICKET_CREATED",
            "ticket_id": ticket_id,
            "user_id": user_id,
            "lambda_request_id": context.aws_request_id
        }))

        response_data = {"status": "success", "ticket_id": ticket_id, "created_at": created_at, "message": f"Support ticket {ticket_id} created successfully."}

        if 'actionGroup' in event or 'parameters' in event:
            return {"messageVersion": "1.0", "response": {"actionGroup": event.get('actionGroup', ''), "function": event.get('function', ''), "functionResponse": {"responseBody": {"TEXT": {"body": json.dumps(response_data)}}}}}

        return {'statusCode': 200, 'headers': {'Content-Type': 'application/json'}, 'body': json.dumps(response_data)}

    except Exception as e:
        print("EXECUTION_ERROR: " + str(e))
        if 'actionGroup' in event or 'parameters' in event:
            return {"messageVersion": "1.0", "response": {"actionGroup": event.get('actionGroup', ''), "function": event.get('function', ''), "functionResponse": {"responseBody": {"TEXT": {"body": json.dumps({"status": "error", "message": str(e)})}}}}}
        return {'statusCode': 500, 'headers': {'Content-Type': 'application/json'}, 'body': json.dumps({'error': str(e)})}
