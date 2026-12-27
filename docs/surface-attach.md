# Instrumented Windows attach experiment

This is a patch-based downstream fork. Do not apply to a running viewer. The Windows native viewer maintained locally is a separate implementation. Base Devolutions/IronRDP de18d6d59a6f13f2d0f56f8ddd92bf0f4a6fc680. Use a fresh checkout of that exact revision. Run python experiments/surface/apply.py PATH_TO_CHECKOUT from this repository. Inside the checkout run cargo test --locked -p ironrdp-agent --lib surface_metrics_test and cargo build --locked -p ironrdp-agent --bin ironrdp-agent. No publication or installation by this experiment.

## Consumers

- Operator selects the normal attach interval or supplies RDP_SURFACE_INTERVAL_MS in 50..2000 before launch. The setting controls refresh scheduling only. Leave RDP_SURFACE_METRICS unset for no extra output.
- Automation can opt in with RDP_SURFACE_METRICS=1. Normal viewer teardown emits one surface_v1 aggregate on stderr. No telemetry service. Isolate that single line locally before invoking python tools/surface_summary.py on stdin. Do not forward other stderr. Abrupt termination may lose the aggregate.
- Agents consume surface.summary.v1 and handle exit 2 as unavailable. Never infer identity, freshness or latency of an application from a successful terminal draw. Durations exclude the cached initial frame and failed draws. No input event data. No new input actuator or network listener.

## Independent batches

1. Monitor owner · validate the aggregate on a disposable viewer with 50, 100 and 250 ms intervals. Compare CPU, measured fetch/draw versus observed lag without reconnect. Keep the existing desktop undisturbed.
2. Viewer owner · port the same counters to the native viewer after private source review. Record DPI, viewport dimensions, resampling, skipped frames and fresh sequence gaps without titles, keys or pixels. Test detach and reattach with unchanged daemon and nested identity.
3. Session owner · use experiments/traces/continuity.py as a synthetic oracle. Require independent verified nested state and fresh frame before an operator-approved action. Invalidate stale evidence on focus loss or reconnect. Provide pause and release controls and single-writer arbitration before extending beyond view-only.
4. Distribution owner · supply signed release, notices, SBOM, clean install, upgrade, detach and rollback evidence. Existing test builds are unsigned diagnostics only.
