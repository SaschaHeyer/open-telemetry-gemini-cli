import grpc
from concurrent import futures
import logging
from opentelemetry.proto.collector.metrics.v1 import metrics_service_pb2_grpc, metrics_service_pb2
from opentelemetry.proto.collector.trace.v1 import trace_service_pb2_grpc, trace_service_pb2
from opentelemetry.proto.collector.logs.v1 import logs_service_pb2_grpc, logs_service_pb2
from google.protobuf.json_format import MessageToJson
from google.cloud import bigquery
from datetime import datetime, timezone
import json
import os

# --- Logging Configuration ---
# Moved to the top to ensure all startup messages are captured.
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

# Add a file handler to log to a file
file_handler = logging.FileHandler('telemetry.log')
file_handler.setLevel(logging.INFO)
file_handler.setFormatter(logging.Formatter('%(asctime)s - %(levelname)s - %(message)s'))
logging.getLogger().addHandler(file_handler)

# Add a file handler for raw telemetry data
raw_telemetry_handler = logging.FileHandler('telemetry_dump.log')
raw_telemetry_handler.setLevel(logging.INFO)
raw_telemetry_handler.setFormatter(logging.Formatter('%(message)s'))
raw_telemetry_logger = logging.getLogger('raw_telemetry')
raw_telemetry_logger.addHandler(raw_telemetry_handler)
raw_telemetry_logger.propagate = False
# --- End Logging Configuration ---

# --- BigQuery Configuration ---
# Make sure you have authenticated with `gcloud auth application-default login`
# and set your project in the environment or explicitly here.
PROJECT_ID = "domainsheyer"  # Your Google Cloud project ID
DATASET_ID = "cli_telemetry"      # Your BigQuery dataset ID
TABLE_ID = "events"          # Your BigQuery table ID

# Initialize BigQuery client
try:
    bigquery_client = bigquery.Client(project=PROJECT_ID, location="US")
    table_ref = bigquery_client.dataset(DATASET_ID).table(TABLE_ID)
    logging.info(f"Successfully initialized BigQuery client for table {PROJECT_ID}.{DATASET_ID}.{TABLE_ID}")
except Exception as e:
    logging.error(f"Failed to initialize BigQuery client: {e}. Data will not be sent to BigQuery.")
    bigquery_client = None
# --- End BigQuery Configuration ---

# Counter for write operations
write_operation_count = 0

# Helper function to extract the value from an OpenTelemetry AnyValue object
def get_any_value(any_value):
    """Converts an OTLP AnyValue to a native Python type."""
    if any_value.HasField("string_value"):
        return any_value.string_value
    if any_value.HasField("bool_value"):
        return any_value.bool_value
    if any_value.HasField("int_value"):
        return any_value.int_value
    if any_value.HasField("double_value"):
        return any_value.double_value
    # Handle other types like array, kvlist if needed
    return None

class MetricsService(metrics_service_pb2_grpc.MetricsServiceServicer):
    def Export(self, request, context):
        raw_telemetry_logger.info(MessageToJson(request))
        global write_operation_count
        logging.info("--- New Telemetry ---")
        
        rows_to_insert = []
        received_time = datetime.now(timezone.utc)

        for resource_metric in request.resource_metrics:
            resource_attributes = {attr.key: get_any_value(attr.value) for attr in resource_metric.resource.attributes}
            # Rename session.id to session_id to avoid BigQuery JSONPath issues
            if 'session.id' in resource_attributes:
                resource_attributes['session_id'] = resource_attributes.pop('session.id')

            for scope_metric in resource_metric.scope_metrics:
                for metric in scope_metric.metrics:
                    metric_type = metric.WhichOneof('data')
                    if not metric_type:
                        continue

                    data_points = getattr(metric, metric_type).data_points
                    
                    for data_point in data_points:
                        write_operation_count += 1
                        attributes = {attr.key: get_any_value(attr.value) for attr in data_point.attributes}
                        if 'session.id' in attributes:
                            attributes['session_id'] = attributes.pop('session.id')
                        
                        if "user_added_lines" in attributes:
                            logging.info(f"User added lines: {attributes['user_added_lines']}")
                        if "user_removed_lines" in attributes:
                            logging.info(f"User removed lines: {attributes['user_removed_lines']}")
                        if "ai_added_lines" in attributes:
                            logging.info(f"AI added lines: {attributes['ai_added_lines']}")
                        if "ai_removed_lines" in attributes:
                            logging.info(f"AI removed lines: {attributes['ai_removed_lines']}")

                        # --- Start of new processing logic ---
                        value_to_store = None
                        type_to_store = metric_type

                        if metric_type == 'sum':
                            if hasattr(data_point, 'as_int'):
                                value_to_store = data_point.as_int
                            elif hasattr(data_point, 'as_double'):
                                value_to_store = data_point.as_double
                            # Log for real-time inspection
                            if metric.name == "gemini_cli.token.usage" and attributes.get("type") in ["input", "output"]:
                                logging.info(f"Token usage ({attributes.get('type')}): {value_to_store}")

                        elif metric_type == 'histogram':
                            # For histograms, calculate the average and store that.
                            if data_point.count > 0 and hasattr(data_point, 'sum'):
                                # Round the value to avoid BigQuery precision errors with NUMERIC type
                                value_to_store = round(data_point.sum / data_point.count, 4)
                                type_to_store = "histogram_avg" # Be specific about what the value represents
                                logging.info(f"Processing metric: {metric.name}, Avg: {value_to_store}")
                        
                        if value_to_store is None:
                            continue
                        # --- End of new processing logic ---

                        # Prepare row for BigQuery
                        row = {
                            "timestamp": received_time.isoformat(),
                            "metric_name": metric.name,
                            "metric_type": type_to_store,
                            "value": value_to_store,
                            "attributes": json.dumps(attributes),
                            "resource_attributes": json.dumps(resource_attributes)
                        }
                        rows_to_insert.append(row)

        if bigquery_client and rows_to_insert:
            try:
                errors = bigquery_client.insert_rows_json(table_ref, rows_to_insert)
                if not errors:
                    logging.info(f"Successfully inserted {len(rows_to_insert)} rows into BigQuery.")
                else:
                    logging.error(f"Encountered errors while inserting rows into BigQuery: {errors}")
            except Exception as e:
                logging.error(f"Failed to insert rows into BigQuery: {e}")

        logging.info(f"--- Total write operations so far: {write_operation_count} ---")
        return metrics_service_pb2.ExportMetricsServiceResponse()

class TraceService(trace_service_pb2_grpc.TraceServiceServicer):
    def Export(self, request, context):
        # You can add similar parsing for traces here if needed
        pass
        return trace_service_pb2.ExportTraceServiceResponse()

class LogsService(logs_service_pb2_grpc.LogsServiceServicer):
    def Export(self, request, context):
        # You can add similar parsing for logs here if needed
        pass
        return logs_service_pb2.ExportLogsServiceResponse()

def serve():
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    metrics_service_pb2_grpc.add_MetricsServiceServicer_to_server(MetricsService(), server)
    trace_service_pb2_grpc.add_TraceServiceServicer_to_server(TraceService(), server)
    logs_service_pb2_grpc.add_LogsServiceServicer_to_server(LogsService(), server)
    server.add_insecure_port('[::]:8080')
    server.start()
    logging.info("gRPC server started on port 8080")
    server.wait_for_termination()

if __name__ == '__main__':
    serve()