#!/bin/bash
set -e

FUNCTION_NAME="order-processor-prod"
REGION="us-east-1"
ROLE_ARN="arn:aws:iam::390403884122:role/lambda-order-processor"

# Create IAM role for Lambda
aws iam create-role \
  --role-name lambda-order-processor \
  --assume-role-policy-document '{"Version":"2012-10-17","Statement":[{"Effect":"Allow","Principal":{"Service":"lambda.amazonaws.com"},"Action":"sts:AssumeRole"}]}' \
  --region $REGION 2>/dev/null || true

aws iam attach-role-policy \
  --role-name lambda-order-processor \
  --policy-arn arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole 2>/dev/null || true

aws iam attach-role-policy \
  --role-name lambda-order-processor \
  --policy-arn arn:aws:iam::aws:policy/AmazonSQSFullAccess 2>/dev/null || true

sleep 10  # Wait for role propagation

# Package Lambda
mkdir -p /tmp/order-processor-pkg
pip install -t /tmp/order-processor-pkg psycopg2-binary 2>/dev/null
cp handler.py /tmp/order-processor-pkg/
cd /tmp/order-processor-pkg
zip -r /tmp/order-processor.zip . -x "*.pyc" "__pycache__/*"
cd -

# Create the function
aws lambda create-function \
  --function-name $FUNCTION_NAME \
  --runtime python3.11 \
  --handler handler.process_order \
  --role $ROLE_ARN \
  --zip-file fileb:///tmp/order-processor.zip \
  --timeout 30 \
  --memory-size 256 \
  --environment "Variables={DB_HOST=orders-db.cluster-abc123.us-east-1.rds.amazonaws.com,DB_PORT=5432,DB_NAME=orders,DB_USER=order_service,DB_PASSWORD=fake}" \
  --region $REGION 2>/dev/null || \
aws lambda update-function-code \
  --function-name $FUNCTION_NAME \
  --zip-file fileb:///tmp/order-processor.zip \
  --region $REGION

# Create SQS queue
aws sqs create-queue \
  --queue-name order-processing-prod \
  --region $REGION 2>/dev/null || true

echo "Deployed $FUNCTION_NAME"
