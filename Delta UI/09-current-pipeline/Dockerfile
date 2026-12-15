FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    QT_QPA_PLATFORM=offscreen \
    HOME=/tmp

WORKDIR /opt/delta
RUN apt-get update && apt-get install -y --no-install-recommends \
        libdbus-1-3 libegl1 libfontconfig1 libgl1 libglib2.0-0 libgomp1 \
        libharfbuzz0b libusb-1.0-0 libx11-6 libxext6 libxi6 libxkbcommon0 libxml2 libxrender1 \
    && rm -rf /var/lib/apt/lists/*

COPY pipeline/requirements.txt pipeline/requirements.txt
RUN python -m pip install --no-cache-dir -r pipeline/requirements.txt \
    && python -m pip check

COPY pipeline/Gui/*.py pipeline/Gui/*.ui pipeline/Gui/about_content.json pipeline/Gui/
COPY pipeline/Scripts/*.py pipeline/Scripts/
COPY pipeline/Configs/kiss_icp_config_*.yaml pipeline/Configs/ExtraDownsampling.blend pipeline/Configs/
COPY exts/delta.robot.ui/delta/robot/ui/*.py exts/delta.robot.ui/delta/robot/ui/
COPY tests/*.py tests/
# The checked-in Qt module may be older than the UI in a fresh checkout.
RUN pyside6-uic pipeline/Gui/pipeline_applet_qt_template.ui \
        -o pipeline/Gui/ui_pipeline_applet_qt_template.py

USER 10001:10001
CMD ["python", "-m", "unittest", "discover", "-s", "tests", "-v"]
