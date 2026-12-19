# mcp-grafana tool inventory (real `tools/list`, image `mcp/grafana:latest`, 2026-12-19)

Datasources exposed by this stack: `prometheus`, `loki`, `tempo`, `testdata`.

## Used in the runbook
- Metrics: `query_prometheus`, `query_prometheus_histogram`, `list_prometheus_metric_names`, `list_prometheus_label_values`
- Logs: `query_loki_logs`, `list_loki_label_values`, `find_error_pattern_logs`, `query_loki_stats`
- Alerts: `alerting_manage_rules` (list/inspect rules and state), `alerting_manage_routing`, `list_alert_groups`
- Dashboards: `search_dashboards`, `get_dashboard_summary`, `generate_deeplink`
- Anything else (including Tempo): `grafana_api_request`

## Tempo: no dedicated tool
The list contains **no Tempo/trace tool** (no `query_tempo`, no `search_traces`). Traces go through `grafana_api_request` against the Grafana datasource proxy, or plain curl (both documented in `runbook.md`). Practise the curl fallback.

## Full list
- add_activity_to_incident
- alerting_manage_routing
- alerting_manage_rules
- analyze_loki_labels
- check_datasources_health
- create_annotation
- create_datasource
- create_folder
- create_incident
- create_snapshot
- delete_snapshot
- find_error_pattern_logs
- find_slow_requests
- generate_deeplink
- get_alert_group
- get_annotation_tags
- get_annotations
- get_assertions
- get_current_oncall_users
- get_dashboard_by_uid
- get_dashboard_panel_queries
- get_dashboard_property
- get_dashboard_summary
- get_datasource
- get_incident
- get_oncall_shift
- get_panel_image
- get_plugin
- get_sift_analysis
- get_sift_investigation
- get_snapshot
- grafana_api_request
- install_plugin
- list_alert_groups
- list_datasources
- list_incidents
- list_loki_label_names
- list_loki_label_values
- list_oncall_schedules
- list_oncall_teams
- list_oncall_users
- list_prometheus_label_names
- list_prometheus_label_values
- list_prometheus_metric_metadata
- list_prometheus_metric_names
- list_provisioning_repositories
- list_pyroscope_label_names
- list_pyroscope_label_values
- list_pyroscope_profile_types
- list_sift_investigations
- list_snapshots
- query_loki_logs
- query_loki_patterns
- query_loki_stats
- query_prometheus
- query_prometheus_histogram
- query_pyroscope
- search_dashboards
- search_folders
- search_plugin_information
- suggest_loki_alloy_label_config
- update_annotation
- update_dashboard
- update_datasource
- validate_provisioning_file
