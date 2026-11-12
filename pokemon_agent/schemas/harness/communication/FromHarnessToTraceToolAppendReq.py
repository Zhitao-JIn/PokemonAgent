"""harness 到 trace 门面的按账名区分的请求联合。"""

from typing import Annotated

from pydantic import Field

from .TraceAppendReq import TraceRequestVariants

TraceAppendReq = Annotated[TraceRequestVariants, Field(discriminator="kind")]
