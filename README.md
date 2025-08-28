# 📊 OpenTelemetry Gemini CLI Backend

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Python 3.9+](https://img.shields.io/badge/python-3.9+-blue.svg)](https://www.python.org/downloads/release/python-390/)
[![gRPC](https://img.shields.io/badge/gRPC-v1.46.3-brightgreen.svg)](https://grpc.io/)
[![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-v1.15.0-orange.svg)](https://opentelemetry.io/)

A custom Python service to receive and process OpenTelemetry (OTLP) data from the [Gemini CLI](https://github.com/google/gemini-cli), providing real-time insights into your AI-assisted development workflow.

This backend ingests telemetry data, stores it in a partitioned Google BigQuery table, and enables you to build powerful dashboards for analyzing your CLI usage, token consumption, and more.

## ✨ Features

*   **OTLP gRPC Server:** A high-performance Python server for ingesting OpenTelemetry metrics.
*   **BigQuery Integration:** Securely streams data to a partitioned BigQuery table for cost-effective, long-term storage and analysis.
*   **Day-Partitioned Tables:** Automatically partitions data by day to optimize query performance and reduce costs.
*   **Detailed Telemetry:** Captures a wide range of metrics, including token usage, tool calls, and file operations.
*   **Session-Based Tracking:** Tracks metrics on a per-session basis, allowing for granular analysis of individual CLI sessions.

## 🏛️ Architecture

The project follows a simple, scalable architecture:

```
+-----------------+      +--------------------------+      +---------------------+
|   Gemini CLI    |----->|  OTLP gRPC Server (Python) |----->|  Google BigQuery    |
| (Telemetry Data)|      |      (main.py)           |      | (Partitioned Table) |
+-----------------+      +--------------------------+      +---------------------+
```

1.  **Gemini CLI:** The source of telemetry data, configured to send OTLP metrics to the gRPC server.
2.  **OTLP gRPC Server (`main.py`):** A Python server that listens for incoming OTLP metrics, parses them, and streams them into BigQuery.
3.  **Google BigQuery:** The data backend where telemetry data is stored in a day-partitioned `events` table.

## 🛠️ Local Setup

To set up and run the project locally, please follow these steps:

### 1. Prerequisites

Ensure you have the following tools installed:

*   [Google Cloud SDK](https://cloud.google.com/sdk/docs/install) (with the `bq` component)
*   [Python 3.9+](https://www.python.org/downloads/)

### 2. Install Dependencies

Clone the repository and install the required Python packages:

```bash
git clone https://github.com/your-username/open-telemetry-gemini-cli.git
cd open-telemetry-gemini-cli
pip install -r requirements.txt
```

### 3. Configure Google Cloud

First, authenticate the `gcloud` CLI with your user account:

```bash
gcloud auth login
```

Next, set up Application Default Credentials, which the Python script will use to authenticate to BigQuery:

```bash
gcloud auth application-default login
```

### 4. Set up BigQuery

The service requires a specific dataset and a partitioned table to exist in your Google Cloud project.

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

### 5. Run the Service

Finally, start the gRPC server:

```bash
python3 main.py
```

The server will start and listen for telemetry data on port `8080`.

## ⚙️ Gemini CLI Configuration

To configure the Gemini CLI to send telemetry data to your local service, add the following to your `settings.json` file. You can typically find this file at `~/.config/gemini/settings.json`.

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

This configures an insecure gRPC target, which is suitable for local testing.

## 📈 Data Analysis and Visualization

With your data flowing into BigQuery, you can now run SQL queries to analyze it.

### Understanding the Data: Session Handling

It is important to understand how metrics are tracked to analyze them correctly.

*   **Data is Per-Session:** Cumulative metrics like `gemini_cli.token.usage` are tracked on a per-session basis. The counter starts at 0 when a new CLI session begins and accumulates from there.
*   **Session ID:** Each event is tagged with a unique `session.id` attribute (found in the `attributes` and `resource_attributes` columns). This allows you to group all events that belong to a single session.
*   **Calculating Total Usage:** Because the token metric is a cumulative counter that resets for each session, you cannot simply `SUM(value)` to get the overall total. Instead, you must first find the maximum value for each session, and then sum those maximums together.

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