"""Which GPUs can be priced.

ServeRoofline models specific parts (H100 *SXM*, A100 *80 GB*, RTX PRO 6000 *Server Edition*, ...). Each adapter maps
its provider's names to these keys strictly: a variant with different memory, bandwidth or interconnect (H100 PCIe or
NVL, A100 40 GB) is left out instead of being priced as the wrong GPU.
"""

from __future__ import annotations

import serveroofline as sr


def is_known(key: str) -> bool:
    return key in sr.GPUS
