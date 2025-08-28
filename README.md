# 📊 OpenTelemetry Gemini CLI Backend

This project provides a custom Python service to receive and process OpenTelemetry (OTLP) data from the [Gemini CLI](https://github.com/google/gemini-cli). The service acts as a gRPC server that ingests telemetry data and stores it in a partitioned Google BigQuery table for efficient analysis and visualization.

## 🏛️ Architecture

The project consists of two main components:

1.  **OTLP gRPC Server (`main.py`):** A Python server that listens for incoming OTLP metrics via gRPC. It parses the metrics and streams them into BigQuery.
2.  **Google BigQuery:** The backend for storing all telemetry data. The data is stored in a `events` table that is partitioned by day for cost and performance optimization.

## 🛠️ Local Setup

To set up and run the project locally, you will need to have the following tools installed:

*   [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) (with the `bq` component)
*   [Python 3](https://www.python.org/downloads/)

### 1. Install Dependencies

Clone the repository and install the required Python packages:

```bash
pip install -r requirements.txt
```

### 2. Configure Google Cloud

First, authenticate the gcloud CLI with your user account:
```bash
gcloud auth login
```

Next, set up Application Default Credentials, which the Python script will use to authenticate to BigQuery:

```bash
gcloud auth application-default login
```

### 3. Set up BigQuery

The service requires a specific dataset and a partitioned table to exist in your Google Cloud project. Use the `bq` command-line tool to create them.

First, create the dataset:
```bash
bq mk --dataset --description 'Dataset for Gemini CLI Telemetry' YOUR_PROJECT_ID:cli_telemetry
```

Next, create the partitioned table:

```bash
bq mk --table \
  --time_partitioning_field timestamp \
  --time_partitioning_type DAY \
  --description 'Daily partitioned table for telemetry events' \
  YOUR_PROJECT_ID:cli_telemetry.events \
  'timestamp:TIMESTAMP,metric_name:STRING,metric_type:STRING,value:NUMERIC,attributes:STRING,resource_attributes:STRING'
```

**Note:** Replace `YOUR_PROJECT_ID` with your actual Google Cloud project ID.

### 4. Run the Service

Finally, start the gRPC server:

```bash
python3 main.py
```
The server will start and listen for telemetry data on port `8080`.

## ⚙️ Gemini CLI Configuration

To configure the Gemini CLI to send telemetry data to your local service, you need to add the following to your `settings.json` file. This configures an insecure gRPC target, which is suitable for local testing.

```json
{
  "telemetry": {
    "enabled": true,
    "target": "custom",
    "otlpEndpoint": "localhost:8080",
    "otlpInsecure": true,
    "logPrompts": true
  }
}
```

## 📈 Data Analysis and Visualization

With your data flowing into BigQuery, you can now run SQL queries to analyze it. For ideas on what kinds of charts and dashboards to build, please see the [idea.md](idea.md) file in this repository.

### Understanding the Data: Session Handling

It is important to understand how metrics are tracked to analyze them correctly.

- **Data is Per-Session:** Cumulative metrics like `gemini_cli.token.usage` are tracked on a per-session basis. The counter starts at 0 when a new CLI session begins and accumulates from there.

- **Session ID:** Each event is tagged with a unique `session.id` attribute (found in the `attributes` and `resource_attributes` columns). This allows you to group all events that belong to a single session.

- **Calculating Total Usage:** Because the token metric is a cumulative counter that resets for each session, you cannot simply `SUM(value)` to get the overall total. Instead, you must first find the maximum value for each session, and then sum those maximums together.

Here is an example BigQuery query to correctly calculate the total token usage across all sessions:

```sql
-- This query calculates the total token usage across all sessions
WITH SessionTotals AS (
  SELECT
    JSON_EXTRACT_SCALAR(attributes, '$."session.id"') AS session_id,
    MAX(value) AS total_tokens_for_session
  FROM
    `YOUR_PROJECT_ID.cli_telemetry.events`
  WHERE
    metric_name = 'gemini_cli.token.usage'
  GROUP BY
    session_id
)
SELECT
  SUM(total_tokens_for_session) AS grand_total_tokens
FROM
  SessionTotals;
```

## 🙏 Contributing

Contributions are welcome! Please feel free to open an issue or submit a pull request.

## 📄 License

This project is licensed under the Apache License 2.0. See the [LICENSE](LICENSE) file for details.
