import json
import socket
import os
import time
import traceback

DB_HOST = os.environ.get("DB_HOST", "orders-db.cluster-abc123.us-east-1.rds.amazonaws.com")
DB_PORT = int(os.environ.get("DB_PORT", 5432))
DB_USER = os.environ.get("DB_USER", "order_service")
DB_NAME = os.environ.get("DB_NAME", "orders")

# BUG: Global connection cache that grows unbounded across warm Lambda invocations
_connection_pool = []
MAX_POOL_BROKEN = 100  # Way too high, and never actually checked


def _get_db_connection():
    """Attempts TCP connection to database. Connection leak bug: appends to global list, never removes."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(5)
    try:
        sock.connect((DB_HOST, DB_PORT))
        _connection_pool.append(sock)  # BUG: leaked socket, never closed
        return sock
    except (socket.timeout, socket.gaierror, ConnectionRefusedError, OSError) as e:
        sock.close()
        raise ConnectionError(
            f"FATAL: could not connect to database at {DB_HOST}:{DB_PORT} - "
            f"connection pool exhausted ({len(_connection_pool)} leaked connections). "
            f"Error: {e}"
        )


def process_order(event, context):
    """Process incoming order from SQS trigger."""
    results = []
    errors = []

    for record in event.get("Records", []):
        body = json.loads(record["body"])
        order_id = body.get("order_id")

        try:
            # BUG: Creates new connection per record, accumulates in _connection_pool
            conn = _get_db_connection()

            # Simulate query execution time
            time.sleep(0.1)

            # In real code this would be:
            # cur.execute("INSERT INTO orders ...")
            # But connection to fake host fails, demonstrating the pool exhaustion pattern

            results.append({"order_id": order_id, "status": "confirmed"})

        except ConnectionError as e:
            errors.append({"order_id": order_id, "error": str(e)})
            print(f"ERROR: Order {order_id} failed: {e}")

        except Exception as e:
            errors.append({"order_id": order_id, "error": str(e)})
            print(f"ERROR: Unexpected error processing order {order_id}: {traceback.format_exc()}")

    if errors and not results:
        raise Exception(
            f"All {len(errors)} orders failed. Last error: {errors[-1]['error']}. "
            f"Connection pool size: {len(_connection_pool)}. "
            f"Host: {DB_HOST}:{DB_PORT}"
        )

    return {
        "statusCode": 200,
        "body": json.dumps({"processed": results, "failed": errors})
    }


def check_order_status(event, context):
    """HTTP API endpoint to check order status. Same connection leak pattern."""
    order_id = event.get("pathParameters", {}).get("order_id")

    if not order_id:
        return {"statusCode": 400, "body": json.dumps({"error": "order_id required"})}

    try:
        conn = _get_db_connection()
        # Would query DB here
        return {"statusCode": 200, "body": json.dumps({"order_id": order_id, "status": "unknown"})}
    except ConnectionError as e:
        print(f"ERROR: Status check failed for {order_id}: {e}")
        return {"statusCode": 503, "body": json.dumps({"error": "database unavailable", "detail": str(e)})}
