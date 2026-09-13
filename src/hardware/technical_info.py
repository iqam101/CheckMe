from typing import Any, Dict, List

from .utils import get_secure_boot_state
from .wmi_snapshot import fragment


def _as_list(data: Any) -> List[Dict[str, Any]]:
    """Normalise a ConvertTo-Json result that collapses single items into an object."""
    if not data:
        return []
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [d for d in data if isinstance(d, dict)]
    return []


def _get_tpm(snapshot=None) -> str:
    """Report the real TPM state. Never assume a TPM is present."""
    tpm = fragment(snapshot, "tpm")
    items = _as_list(tpm)
    if not items:
        return "No TPM detected (or not accessible without administrator rights)"

    item = items[0]
    # SpecVersion looks like "2.0, 0, 1.16" - the first field is the spec level.
    spec_raw = str(item.get("SpecVersion") or "").strip()
    spec = spec_raw.split(",")[0].strip() if spec_raw else ""

    enabled = item.get("IsEnabled_InitialValue")
    activated = item.get("IsActivated_InitialValue")

    label = f"TPM {spec}" if spec else "TPM present"
    if enabled is True and activated is True:
        return f"{label} - enabled and activated"
    if enabled is True:
        return f"{label} - enabled"
    if enabled is False:
        return f"{label} - present but disabled in firmware"
    return f"{label} - state not reported"


def get_technical_specs(snapshot=None) -> Dict[str, Any]:
    """Inspect camera, audio endpoints, USB host controllers, TPM and Secure Boot.

    Every field below is queried from the running machine. Anything Windows does not
    report is returned as 'not detected' rather than filled with a plausible default.
    """
    info: Dict[str, Any] = {
        "usb_controllers": [],
        "webcam": "No integrated camera detected",
        "has_webcam": False,
        "cameras": [],
        "audio_outputs": [],
        "audio_inputs": [],
        "audio_codec": "No active audio output device",
        "microphone": "No active microphone detected",
        "tpm_status": "Unknown",
        "secure_boot": "Unknown",
    }

    # 1. Cameras. Only devices Windows reports as present are counted, and the real
    #    device status is surfaced so a broken/disabled camera is visible as such.
    cam_data = fragment(snapshot, "pnp_cameras")
    cameras = []
    for c in _as_list(cam_data):
        name = str(c.get("FriendlyName") or "").strip()
        if not name:
            continue
        status = str(c.get("Status") or "Unknown").strip()
        cameras.append({"name": name, "status": status, "is_ok": status.upper() == "OK"})

    info["cameras"] = cameras
    if cameras:
        info["has_webcam"] = True
        working = next((c for c in cameras if c["is_ok"]), None)
        primary = working or cameras[0]
        suffix = "" if primary["is_ok"] else f" - device status: {primary['status']}"
        info["webcam"] = f"{primary['name']}{suffix}"

    # 2. Audio endpoints, split into playback and capture. No vendor name is assumed.
    audio_data = fragment(snapshot, "pnp_audio")
    outputs: List[str] = []
    inputs: List[str] = []
    capture_words = ("microphone", "mic ", "line in", "stereo mix", "input")
    for a in _as_list(audio_data):
        name = str(a.get("FriendlyName") or "").strip()
        if not name:
            continue
        if any(w in name.lower() for w in capture_words):
            if name not in inputs:
                inputs.append(name)
        elif name not in outputs:
            outputs.append(name)

    info["audio_outputs"] = outputs
    info["audio_inputs"] = inputs
    if outputs:
        info["audio_codec"] = outputs[0]
    if inputs:
        info["microphone"] = inputs[0]

    # 3. USB host controllers and root hubs - these describe the real port topology.
    usb_data = fragment(snapshot, "pnp_usb")
    controllers: List[str] = []
    for u in _as_list(usb_data):
        name = str(u.get("FriendlyName") or "").strip()
        if name and name not in controllers:
            controllers.append(name)
    info["usb_controllers"] = controllers

    # 4. Firmware security state.
    info["tpm_status"] = _get_tpm(snapshot)
    info["secure_boot"] = get_secure_boot_state()

    return info
