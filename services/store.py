"""
services/store.py - Unified storage layer for Local JSON Demo Mode and AWS DynamoDB.

Both modes share the same product and order functions.
STORAGE_MODE="json" uses local JSON files.
STORAGE_MODE="dynamodb" uses AWS DynamoDB through boto3 credentials.
"""

from datetime import datetime, timezone
from decimal import Decimal
import json
import os
import uuid

import boto3
from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import (
    BotoCoreError,
    ClientError,
    NoCredentialsError,
    PartialCredentialsError,
)
from flask import current_app

from config import CATEGORIES


class StorageError(RuntimeError):
    """Raised when the active storage backend cannot complete a request safely."""


# ---------------------------------------------------------------------------
# Shared validation and normalization helpers
# ---------------------------------------------------------------------------

def _validate_item_payload(data):
    """Validate and normalize product form data."""
    name = str(data.get("name", "")).strip()
    category = str(data.get("category", "")).strip()
    description = str(data.get("description", "")).strip()
    image = str(data.get("image", "")).strip() or "products/bridal-haram-set.jpg"
    featured_raw = data.get("featured", False)
    featured = featured_raw in (True, "true", "True", "1", "on", "yes")

    if not name:
        raise ValueError("Please enter a jewellery name.")
    if category not in CATEGORIES:
        raise ValueError("Please choose a valid jewellery category.")

    try:
        price = int(round(float(str(data.get("price", "")).strip())))
    except (TypeError, ValueError):
        raise ValueError("Price must be a valid number in rupees.")

    if price < 0:
        raise ValueError("Price cannot be negative.")

    # Stock is optional in older admin forms. Preserve it during edits below.
    stock_raw = data.get("stock", None)
    stock = None
    if stock_raw not in (None, ""):
        try:
            stock = int(stock_raw)
        except (TypeError, ValueError):
            raise ValueError("Stock must be a whole number.")
        if stock < 0:
            raise ValueError("Stock cannot be negative.")

    result = {
        "name": name,
        "category": category,
        "price": price,
        "description": description,
        "image": image,
        "featured": featured,
        "updated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if stock is not None:
        result["stock"] = stock
    return result


def _convert_decimals(value):
    """Convert DynamoDB Decimal values into JSON-friendly Python numbers."""
    if isinstance(value, Decimal):
        return int(value) if value % 1 == 0 else float(value)
    if isinstance(value, list):
        return [_convert_decimals(v) for v in value]
    if isinstance(value, dict):
        return {k: _convert_decimals(v) for k, v in value.items()}
    return value


def _to_dynamodb(value):
    """Convert Python floats and nested values to DynamoDB-compatible values."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    if isinstance(value, list):
        return [_to_dynamodb(v) for v in value]
    if isinstance(value, dict):
        return {k: _to_dynamodb(v) for k, v in value.items()}
    return value


def _normalize_item(raw_item, pk_name="id", sk_name=None):
    """Ensure DynamoDB products have the standard id field."""
    item = _convert_decimals(dict(raw_item))
    if "id" not in item:
        if sk_name and sk_name in item:
            item["id"] = str(item[sk_name])
        elif pk_name in item:
            item["id"] = str(item[pk_name])
    return item


# ---------------------------------------------------------------------------
# JSON product storage
# ---------------------------------------------------------------------------

def _read_json_items():
    path = current_app.config["JSON_DATA_FILE"]
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)
    return data if isinstance(data, list) else []


def _write_json_items(items):
    path = current_app.config["JSON_DATA_FILE"]
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(items, file, indent=2, ensure_ascii=False)
        file.write("\n")


# ---------------------------------------------------------------------------
# DynamoDB product helpers
# ---------------------------------------------------------------------------

def _get_dynamodb_table():
    region = current_app.config.get("AWS_REGION", "ap-south-1")
    table_name = current_app.config.get("DYNAMODB_TABLE", "SouthIndianJewellery")
    endpoint_url = current_app.config.get("DYNAMODB_ENDPOINT")
    kwargs = {"region_name": region}
    if endpoint_url:
        kwargs["endpoint_url"] = endpoint_url
    return boto3.resource("dynamodb", **kwargs).Table(table_name)


def _get_table_key_names(table):
    pk_name = None
    sk_name = None
    for entry in table.key_schema:
        if entry.get("KeyType") == "HASH":
            pk_name = entry.get("AttributeName")
        elif entry.get("KeyType") == "RANGE":
            sk_name = entry.get("AttributeName")
    return pk_name or "id", sk_name


def _translate_aws_error(exc, table_name):
    if isinstance(exc, (NoCredentialsError, PartialCredentialsError)):
        return StorageError(
            "AWS credentials were not found. Attach an IAM Role on EC2, "
            "run 'aws configure' locally, or set STORAGE_MODE=json for demo mode."
        )
    if isinstance(exc, ClientError):
        error_code = exc.response.get("Error", {}).get("Code", "UnknownError")
        if error_code == "ResourceNotFoundException":
            return StorageError(
                f"DynamoDB table '{table_name}' was not found in the configured region."
            )
        if error_code in ("AccessDeniedException", "UnrecognizedClientException"):
            return StorageError(
                f"AWS denied access to DynamoDB table '{table_name}'. "
                "Check your IAM Role or AWS CLI permissions."
            )
        return StorageError(
            f"AWS DynamoDB error ({error_code}) while accessing '{table_name}'."
        )
    return StorageError(f"Could not connect to AWS DynamoDB ({type(exc).__name__}).")


def _dynamo_scan_all(table, filter_expression=None):
    scan_kwargs = {}
    if filter_expression is not None:
        scan_kwargs["FilterExpression"] = filter_expression
    results = []
    response = table.scan(**scan_kwargs)
    results.extend(response.get("Items", []))
    while "LastEvaluatedKey" in response:
        scan_kwargs["ExclusiveStartKey"] = response["LastEvaluatedKey"]
        response = table.scan(**scan_kwargs)
        results.extend(response.get("Items", []))
    return results


def _dynamo_find_raw_by_id(table, pk_name, sk_name, item_id):
    if not sk_name:
        response = table.get_item(Key={pk_name: item_id})
        if response.get("Item"):
            return response["Item"]

    expression = Attr("id").eq(item_id)
    if sk_name and sk_name != "id":
        expression = expression | Attr(sk_name).eq(item_id)
    matches = _dynamo_scan_all(table, filter_expression=expression)
    return matches[0] if matches else None


def _build_dynamo_key(raw_item, pk_name, sk_name):
    key = {pk_name: raw_item[pk_name]}
    if sk_name:
        key[sk_name] = raw_item[sk_name]
    return key


# ---------------------------------------------------------------------------
# Public product functions
# ---------------------------------------------------------------------------

def list_items(category=None):
    mode = current_app.config.get("STORAGE_MODE", "json")

    if mode == "json":
        items = _read_json_items()
        if category:
            return [item for item in items if item.get("category") == category]
        return items

    if mode == "dynamodb":
        table_name = current_app.config.get("DYNAMODB_TABLE", "SouthIndianJewellery")
        try:
            table = _get_dynamodb_table()
            pk_name, sk_name = _get_table_key_names(table)
            if category and pk_name == "category":
                response = table.query(
                    KeyConditionExpression=Key("category").eq(category)
                )
                raw_items = response.get("Items", [])
            elif category:
                raw_items = _dynamo_scan_all(
                    table, filter_expression=Attr("category").eq(category)
                )
            else:
                raw_items = _dynamo_scan_all(table)
            return [_normalize_item(item, pk_name, sk_name) for item in raw_items]
        except (
            NoCredentialsError, PartialCredentialsError, ClientError, BotoCoreError
        ) as exc:
            raise _translate_aws_error(exc, table_name) from exc

    raise ValueError(f"Unsupported STORAGE_MODE: {mode}")


def filter_items(query="", category="", sort=""):
    items = list_items(category=category or None)
    clean_query = (query or "").strip().lower()
    if clean_query:
        items = [
            item for item in items
            if clean_query in " ".join([
                str(item.get("name", "")),
                str(item.get("category", "")),
                str(item.get("description", "")),
            ]).lower()
        ]
    if sort == "price_asc":
        items = sorted(items, key=lambda item: int(item.get("price", 0)))
    elif sort == "price_desc":
        items = sorted(
            items, key=lambda item: int(item.get("price", 0)), reverse=True
        )
    return items


def get_item(item_id):
    mode = current_app.config.get("STORAGE_MODE", "json")
    if mode == "json":
        return next(
            (item for item in _read_json_items() if item.get("id") == item_id),
            None,
        )

    if mode == "dynamodb":
        table_name = current_app.config.get("DYNAMODB_TABLE", "SouthIndianJewellery")
        try:
            table = _get_dynamodb_table()
            pk_name, sk_name = _get_table_key_names(table)
            raw = _dynamo_find_raw_by_id(table, pk_name, sk_name, item_id)
            return _normalize_item(raw, pk_name, sk_name) if raw else None
        except (
            NoCredentialsError, PartialCredentialsError, ClientError, BotoCoreError
        ) as exc:
            raise _translate_aws_error(exc, table_name) from exc

    raise ValueError(f"Unsupported STORAGE_MODE: {mode}")


def save_item(data, item_id=None):
    cleaned = _validate_item_payload(data)
    mode = current_app.config.get("STORAGE_MODE", "json")

    if mode == "json":
        items = _read_json_items()
        if item_id:
            for index, existing in enumerate(items):
                if existing.get("id") == item_id:
                    # Keep existing stock when the admin form does not include it.
                    if "stock" not in cleaned:
                        cleaned["stock"] = existing.get("stock", 0)
                    updated = {**existing, **cleaned, "id": item_id}
                    items[index] = updated
                    _write_json_items(items)
                    return updated
            raise LookupError("Jewellery item not found.")

        new_item = {"id": f"jw-{uuid.uuid4().hex[:8]}", **cleaned}
        if "stock" not in new_item:
            new_item["stock"] = 0
        items.append(new_item)
        _write_json_items(items)
        return new_item

    if mode == "dynamodb":
        table_name = current_app.config.get("DYNAMODB_TABLE", "SouthIndianJewellery")
        try:
            table = _get_dynamodb_table()
            pk_name, sk_name = _get_table_key_names(table)
            resolved_id = item_id or f"jw-{uuid.uuid4().hex[:8]}"
            old_key = None
            existing = None

            if item_id:
                existing = _dynamo_find_raw_by_id(
                    table, pk_name, sk_name, item_id
                )
                if existing is None:
                    raise LookupError("Jewellery item not found.")
                old_key = _build_dynamo_key(existing, pk_name, sk_name)
                if "stock" not in cleaned:
                    cleaned["stock"] = _convert_decimals(
                        existing.get("stock", 0)
                    )

            record = {**(existing or {}), **cleaned, "id": resolved_id}
            if "stock" not in record:
                record["stock"] = 0
            if pk_name not in record:
                record[pk_name] = resolved_id
            if sk_name and sk_name not in record:
                record[sk_name] = resolved_id

            new_key = _build_dynamo_key(record, pk_name, sk_name)
            table.put_item(Item=_to_dynamodb(record))
            if old_key and old_key != new_key:
                table.delete_item(Key=old_key)
            return _normalize_item(record, pk_name, sk_name)
        except LookupError:
            raise
        except (
            NoCredentialsError, PartialCredentialsError, ClientError, BotoCoreError
        ) as exc:
            raise _translate_aws_error(exc, table_name) from exc

    raise ValueError(f"Unsupported STORAGE_MODE: {mode}")


def delete_item(item_id):
    mode = current_app.config.get("STORAGE_MODE", "json")
    if mode == "json":
        items = _read_json_items()
        remaining = [item for item in items if item.get("id") != item_id]
        if len(remaining) == len(items):
            return False
        _write_json_items(remaining)
        return True

    if mode == "dynamodb":
        table_name = current_app.config.get("DYNAMODB_TABLE", "SouthIndianJewellery")
        try:
            table = _get_dynamodb_table()
            pk_name, sk_name = _get_table_key_names(table)
            existing = _dynamo_find_raw_by_id(table, pk_name, sk_name, item_id)
            if existing is None:
                return False
            table.delete_item(Key=_build_dynamo_key(existing, pk_name, sk_name))
            return True
        except (
            NoCredentialsError, PartialCredentialsError, ClientError, BotoCoreError
        ) as exc:
            raise _translate_aws_error(exc, table_name) from exc

    raise ValueError(f"Unsupported STORAGE_MODE: {mode}")


# ---------------------------------------------------------------------------
# JSON order storage
# ---------------------------------------------------------------------------

def _read_json_orders():
    path = current_app.config.get(
        "ORDERS_JSON_FILE",
        os.path.join(current_app.root_path, "data", "orders.json"),
    )
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as file:
        data = json.load(file)
    return data if isinstance(data, list) else []


def _write_json_orders(orders):
    path = current_app.config.get(
        "ORDERS_JSON_FILE",
        os.path.join(current_app.root_path, "data", "orders.json"),
    )
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(orders, file, indent=2, ensure_ascii=False)
        file.write("\n")


def _get_orders_dynamodb_table():
    region = current_app.config.get("AWS_REGION", "ap-south-1")
    table_name = current_app.config.get("ORDERS_TABLE", "ParinayaJewelsOrders")
    endpoint_url = current_app.config.get("DYNAMODB_ENDPOINT")
    kwargs = {"region_name": region}
    if endpoint_url:
        kwargs["endpoint_url"] = endpoint_url
    return boto3.resource("dynamodb", **kwargs).Table(table_name)


def save_order(order_data):
    """Create and save a new order; returns it with its generated order_id."""
    order = dict(order_data)
    order["order_id"] = f"PJ-{uuid.uuid4().hex[:10].upper()}"
    order.setdefault("status", "Pending")
    order["created_at"] = datetime.now(timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )

    mode = current_app.config.get("STORAGE_MODE", "json")
    if mode == "json":
        orders = _read_json_orders()
        orders.append(order)
        _write_json_orders(orders)
        return order

    if mode == "dynamodb":
        table_name = current_app.config.get("ORDERS_TABLE", "ParinayaJewelsOrders")
        try:
            _get_orders_dynamodb_table().put_item(Item=_to_dynamodb(order))
            return order
        except (
            NoCredentialsError, PartialCredentialsError, ClientError, BotoCoreError
        ) as exc:
            raise _translate_aws_error(exc, table_name) from exc

    raise ValueError(f"Unsupported STORAGE_MODE: {mode}")


def get_order(order_id):
    """Return one order by its order ID, or None if it does not exist."""
    mode = current_app.config.get("STORAGE_MODE", "json")
    if mode == "json":
        return next(
            (order for order in _read_json_orders()
             if order.get("order_id") == order_id),
            None,
        )

    if mode == "dynamodb":
        table_name = current_app.config.get("ORDERS_TABLE", "ParinayaJewelsOrders")
        try:
            response = _get_orders_dynamodb_table().get_item(
                Key={"order_id": order_id}
            )
            order = response.get("Item")
            return _convert_decimals(order) if order else None
        except (
            NoCredentialsError, PartialCredentialsError, ClientError, BotoCoreError
        ) as exc:
            raise _translate_aws_error(exc, table_name) from exc

    raise ValueError(f"Unsupported STORAGE_MODE: {mode}")


def list_orders():
    """Return every order."""
    mode = current_app.config.get("STORAGE_MODE", "json")
    if mode == "json":
        return _read_json_orders()

    if mode == "dynamodb":
        table_name = current_app.config.get("ORDERS_TABLE", "ParinayaJewelsOrders")
        try:
            return [
                _convert_decimals(order)
                for order in _dynamo_scan_all(_get_orders_dynamodb_table())
            ]
        except (
            NoCredentialsError, PartialCredentialsError, ClientError, BotoCoreError
        ) as exc:
            raise _translate_aws_error(exc, table_name) from exc

    raise ValueError(f"Unsupported STORAGE_MODE: {mode}")


def update_order_status(order_id, new_status):
    """Change an order status in JSON or DynamoDB."""
    allowed_statuses = {
        "Pending", "Confirmed", "Shipped", "Delivered", "Cancelled"
    }
    if new_status not in allowed_statuses:
        raise ValueError("Invalid order status.")

    mode = current_app.config.get("STORAGE_MODE", "json")
    if mode == "json":
        orders = _read_json_orders()
        for order in orders:
            if order.get("order_id") == order_id:
                order["status"] = new_status
                _write_json_orders(orders)
                return order
        return None

    if mode == "dynamodb":
        table_name = current_app.config.get("ORDERS_TABLE", "ParinayaJewelsOrders")
        try:
            response = _get_orders_dynamodb_table().update_item(
                Key={"order_id": order_id},
                UpdateExpression="SET #status = :status",
                ExpressionAttributeNames={"#status": "status"},
                ExpressionAttributeValues={":status": new_status},
                ReturnValues="ALL_NEW",
            )
            return _convert_decimals(response.get("Attributes", {}))
        except (
            
            NoCredentialsError, PartialCredentialsError, ClientError, BotoCoreError
        ) as exc:
            raise _translate_aws_error(exc, table_name) from exc

    raise ValueError(f"Unsupported STORAGE_MODE: {mode}")
