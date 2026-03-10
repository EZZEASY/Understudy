"""Create DynamoDB tables for Understudy on AWS."""

import boto3

REGION = "us-east-1"

client = boto3.client("dynamodb", region_name=REGION)

TABLES = [
    {
        "TableName": "understudy-workflows",
        "KeySchema": [
            {"AttributeName": "workflow_id", "KeyType": "HASH"},
            {"AttributeName": "version", "KeyType": "RANGE"},
        ],
        "AttributeDefinitions": [
            {"AttributeName": "workflow_id", "AttributeType": "S"},
            {"AttributeName": "version", "AttributeType": "N"},
            {"AttributeName": "owner_id", "AttributeType": "S"},
            {"AttributeName": "created_at", "AttributeType": "S"},
            {"AttributeName": "is_public", "AttributeType": "S"},
            {"AttributeName": "success_rate", "AttributeType": "N"},
        ],
        "GlobalSecondaryIndexes": [
            {
                "IndexName": "owner_id-created_at-index",
                "KeySchema": [
                    {"AttributeName": "owner_id", "KeyType": "HASH"},
                    {"AttributeName": "created_at", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
            {
                "IndexName": "is_public-success_rate-index",
                "KeySchema": [
                    {"AttributeName": "is_public", "KeyType": "HASH"},
                    {"AttributeName": "success_rate", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
        ],
        "BillingMode": "PAY_PER_REQUEST",
    },
    {
        "TableName": "understudy-runs",
        "KeySchema": [
            {"AttributeName": "run_id", "KeyType": "HASH"},
        ],
        "AttributeDefinitions": [
            {"AttributeName": "run_id", "AttributeType": "S"},
            {"AttributeName": "workflow_id", "AttributeType": "S"},
            {"AttributeName": "start_time", "AttributeType": "S"},
        ],
        "GlobalSecondaryIndexes": [
            {
                "IndexName": "workflow_id-start_time-index",
                "KeySchema": [
                    {"AttributeName": "workflow_id", "KeyType": "HASH"},
                    {"AttributeName": "start_time", "KeyType": "RANGE"},
                ],
                "Projection": {"ProjectionType": "ALL"},
            },
        ],
        "BillingMode": "PAY_PER_REQUEST",
    },
    {
        "TableName": "understudy-concurrency",
        "KeySchema": [
            {"AttributeName": "user_id", "KeyType": "HASH"},
        ],
        "AttributeDefinitions": [
            {"AttributeName": "user_id", "AttributeType": "S"},
        ],
        "BillingMode": "PAY_PER_REQUEST",
    },
]


def create_tables():
    existing = client.list_tables()["TableNames"]
    for table_def in TABLES:
        name = table_def["TableName"]
        if name in existing:
            print(f"  Table '{name}' already exists, skipping.")
            continue
        print(f"  Creating table '{name}'...")
        client.create_table(**table_def)
        waiter = client.get_waiter("table_exists")
        waiter.wait(TableName=name)
        print(f"  Table '{name}' created.")


if __name__ == "__main__":
    create_tables()
    print("Done.")
