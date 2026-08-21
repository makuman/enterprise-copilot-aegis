import json
import boto3
import logging
import sys
import re

logger = logging.getLogger()
logger.setLevel(logging.INFO)
logging.basicConfig(stream=sys.stdout, force=True)

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('orders')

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

    session_attrs = event.get('sessionAttributes', {}) or {}
    authenticated_user_id = session_attrs.get('authenticated_user_id', 'UNKNOWN')
    pool = session_attrs.get('pool', 'UNKNOWN')

    user_id = event.get('user_id') or event.get('input', {}).get('user_id') or event.get('parameters', {}).get('user_id')
    order_id = event.get('order_id') or event.get('input', {}).get('order_id') or event.get('parameters', {}).get('order_id')

    print(json.dumps({
        "audit": True,
        "tool": "check-order-status",
        "authenticated_identity": authenticated_user_id,
        "pool": pool,
        "claimed_user_id": user_id,
        "order_id": order_id,
        "identity_match": authenticated_user_id == user_id,
        "source": "AgentCore/CustomerKbGateway",
        "lambda_request_id": context.aws_request_id
    }))

    try:
        if not user_id or not order_id:
            return {"status": "error", "message": f"Missing required params. Got user_id={user_id}, order_id={order_id}"}

        response = table.get_item(Key={'user_id': str(user_id), 'order_id': str(order_id)})
        item = response.get('Item')
        if not item:
            return {"status": "not_found", "message": f"No order found for user {user_id} with ID {order_id}"}

        clean_item = json.loads(json.dumps(item, default=str))
        print("RETURNING_RESPONSE: " + redact_pii(json.dumps(clean_item)))
        return clean_item

    except Exception as e:
        print("EXECUTION_ERROR: " + str(e))
        return {"status": "error", "message": str(e)}
