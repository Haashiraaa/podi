"""The plug-ins a setup can pick, by kind, with the settings each one takes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.src.api.deps import get_current_user
from backend.src.api.plugin_configs import KINDS
from backend.src.api.schemas import PluginOut

router = APIRouter(prefix="/plugins", tags=["plugins"], dependencies=[Depends(get_current_user)])


@router.get("", response_model=dict[str, list[PluginOut]])
def list_plugins() -> dict[str, list[PluginOut]]:
    return {
        key: [PluginOut(name=name, settings_schema=kind.get(name).settings_model.model_json_schema())
              for name in kind.names()]
        for key, kind in KINDS.items()
    }
