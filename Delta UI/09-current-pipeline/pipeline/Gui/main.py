"""DELTA entry point for the bundled upstream Qt pipeline."""
from pipeline_applet_qt_template import (
    PANEL_IMPORT_ERRORS,
    STAGE_PANEL_CLASSES,
    PipelineAppletWindow,
    main,
)

__all__ = ["PANEL_IMPORT_ERRORS", "STAGE_PANEL_CLASSES", "PipelineAppletWindow", "main"]

if __name__ == "__main__":
    main()
