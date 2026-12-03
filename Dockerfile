FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ngspice git \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /workspace/AnalogPilot
COPY . .
RUN python -m pip install --no-cache-dir -r requirements/demo-py312.txt \
    && python -m pip install --no-cache-dir -e . --no-deps --no-build-isolation \
    && python scripts/fetch_upstream.py
ENV NGSPICE_EXECUTABLE=/usr/bin/ngspice
CMD ["python", "-m", "analogpilot", "list-circuits"]
# Docker daemon is unavailable on the development host; image build is not claimed verified.
# Distribution ngspice may differ from the recorded Windows 47 experiment binary.
# CPU numerical/tools/dashboard image. Optional Windows local-GPU runtime stays on host.
