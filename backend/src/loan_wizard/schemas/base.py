from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class ResponseModel(BaseModel):
    """Base for API responses.

    Fields with defaults are always present in what the server sends, so the exported
    serialisation schema marks them required. The generated TypeScript types then
    match reality instead of making every defaulted field optional.
    """

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)
