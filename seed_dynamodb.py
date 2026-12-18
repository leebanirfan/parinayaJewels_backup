"""
seed_dynamodb.py - Populate an existing AWS DynamoDB table with sample jewellery.

Beginner note:
- This script reads the sample products from data/jewellery.json and inserts
  them into your *existing* DynamoDB table (configured via AWS_REGION and
  DYNAMODB_TABLE in .env).
- It does NOT create or delete any AWS tables, and it NEVER uses hardcoded
  AWS access keys (boto3 uses your EC2 IAM Role or local `aws configure`).

Usage:
    python seed_dynamodb.py --dry-run    # Preview without modifying DynamoDB
    python seed_dynamodb.py              # Insert missing sample items
    python seed_dynamodb.py --overwrite  # Insert or overwrite existing items
"""

import argparse
import json
import os
import sys

import boto3
from botocore.exceptions import BotoCoreError, ClientError, NoCredentialsError, PartialCredentialsError

from config import Config


def load_sample_items(json_path):
    """Load sample South Indian wedding jewellery items from JSON."""
    if not os.path.exists(json_path):
        raise FileNotFoundError(f"Sample data file not found: {json_path}")
    with open(json_path, "r", encoding="utf-8") as file:
        items = json.load(file)
    if not isinstance(items, list):
        raise ValueError("Expected a JSON list of jewellery items.")
    return items


def extract_key_names(table):
    """Read partition key (HASH) and optional sort key (RANGE) from the table."""
    pk_name = None
    sk_name = None
    for entry in table.key_schema:
        if entry.get("KeyType") == "HASH":
            pk_name = entry.get("AttributeName")
        elif entry.get("KeyType") == "RANGE":
            sk_name = entry.get("AttributeName")
    return pk_name or "id", sk_name


def prepare_dynamo_item(raw_item, pk_name, sk_name):
    """Ensure the item dict contains the table's required key attributes."""
    item = dict(raw_item)
    item_id = str(item.get("id", "")).strip()
    if pk_name not in item:
        item[pk_name] = item_id
    if sk_name and sk_name not in item:
        item[sk_name] = item_id
    return item


def main():
    parser = argparse.ArgumentParser(
        description="Seed sample South Indian wedding jewellery into an existing DynamoDB table."
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the items and target table without writing to AWS DynamoDB.",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite items that already exist in DynamoDB instead of skipping them.",
    )
    args = parser.parse_args()

    try:
        samples = load_sample_items(Config.JSON_DATA_FILE)
    except (FileNotFoundError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error reading sample JSON: {exc}")
        return 1

    print(f"Target region : {Config.AWS_REGION}")
    print(f"Target table  : {Config.DYNAMODB_TABLE}")
    print(f"Loaded items  : {len(samples)} from {Config.JSON_DATA_FILE}")

    if args.dry_run:
        print("\n[DRY RUN] No AWS calls made. Items ready to seed:")
        for item in samples:
            print(f"  - {item['id']}: {item['name']} ({item['category']}, ₹{item['price']})")
        return 0

    kwargs = {"region_name": Config.AWS_REGION}
    if Config.DYNAMODB_ENDPOINT:
        kwargs["endpoint_url"] = Config.DYNAMODB_ENDPOINT

    try:
        dynamodb = boto3.resource("dynamodb", **kwargs)
        table = dynamodb.Table(Config.DYNAMODB_TABLE)
        table.load()  # Verifies the existing table is reachable without modifying it.
        pk_name, sk_name = extract_key_names(table)
    except (NoCredentialsError, PartialCredentialsError):
        print(
            "Error: AWS credentials not found. Attach an IAM Role on EC2 or run "
            "'aws configure' locally before seeding DynamoDB."
        )
        return 1
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "UnknownError")
        if code == "ResourceNotFoundException":
            print(
                f"Error: Table '{Config.DYNAMODB_TABLE}' does not exist in {Config.AWS_REGION}. "
                "Please verify DYNAMODB_TABLE and AWS_REGION in your .env file."
            )
        else:
            print(f"AWS error ({code}): {exc.response.get('Error', {}).get('Message', '')}")
        return 1
    except BotoCoreError as exc:
        print(f"AWS connection error: {exc}")
        return 1

    inserted = 0
    skipped = 0
    for sample in samples:
        record = prepare_dynamo_item(sample, pk_name, sk_name)
        key = {pk_name: record[pk_name]}
        if sk_name:
            key[sk_name] = record[sk_name]

        try:
            if not args.overwrite:
                existing = table.get_item(Key=key).get("Item")
                if existing is not None:
                    skipped += 1
                    continue

            table.put_item(Item=record)
            inserted += 1
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "UnknownError")
            print(f"Failed on '{record.get('name', record.get('id'))}' ({code}).")
            return 1

    print(f"\nDone! Inserted/updated: {inserted}, Skipped existing: {skipped}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
