# Supply an operator-reviewed Python base by registry digest.
ARG BASE_IMAGE
FROM ${BASE_IMAGE} AS terminal
COPY --chmod=0444 scripts/workbench_payload.py /opt/agentic_company/workbench_payload.py
RUN mkdir -p /output
LABEL org.agentic_company.sandbox.profile="workbench-terminal-v1"
USER 65534:65534
WORKDIR /input
ENTRYPOINT ["/usr/local/bin/python", "-IB", "/opt/agentic_company/workbench_payload.py"]

FROM terminal AS outline
LABEL org.agentic_company.sandbox.profile="workbench-outline-v1"

FROM terminal AS export
USER root
RUN python -m pip install --no-cache-dir --only-binary=:all: reportlab==4.4.10
COPY --chmod=0444 scripts/delivery_export_profile.py /opt/agentic_company/delivery_export_profile.py
LABEL org.agentic_company.sandbox.profile="workbench-export-v2"
USER 65534:65534

# Alpine CI variant. Approval and execution still pin the exact resulting image ID.
FROM terminal AS browser-alpine
USER root
RUN apk add --no-cache chromium font-liberation \
    && test -x /usr/bin/chromium
ENV HOME=/tmp XDG_CONFIG_HOME=/tmp/chromium-config XDG_CACHE_HOME=/tmp/chromium-cache
LABEL org.agentic_company.sandbox.profile="workbench-browser-v1"
USER 65534:65534

FROM terminal AS browser
ARG CHROMIUM_VERSION
USER root
RUN test -n "${CHROMIUM_VERSION}" \
    && apt-get update \
    && apt-get install -y --no-install-recommends "chromium=${CHROMIUM_VERSION}" fonts-liberation \
    && rm -rf /var/lib/apt/lists/*
ENV XDG_CONFIG_HOME=/tmp/chromium-config XDG_CACHE_HOME=/tmp/chromium-cache
LABEL org.agentic_company.sandbox.profile="workbench-browser-v1"
USER 65534:65534
