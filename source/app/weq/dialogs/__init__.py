"""Qt dialogs package."""

from weq.dialogs.confirm_download import ConfirmDownloadDialog
from weq.dialogs.custom_model_guide import CustomModelGuideDialog
from weq.dialogs.delete_warning import DeleteWarningDialog
from weq.dialogs.file_in_use import FileInUseDialog
from weq.dialogs.first_run import FirstRunDialog
from weq.dialogs.upscale_failures import UpscaleFailuresWindow
from weq.dialogs.upscaler_needed import UpscalerNeededDialog
from weq.dialogs.video_upscale import VideoUpscaleDialog

__all__ = [
    "ConfirmDownloadDialog",
    "CustomModelGuideDialog",
    "DeleteWarningDialog",
    "FileInUseDialog",
    "FirstRunDialog",
    "UpscaleFailuresWindow",
    "UpscalerNeededDialog",
    "VideoUpscaleDialog",
]
