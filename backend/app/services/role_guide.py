"""What each role should see besides the answer.

Two things, both picked by role and by the topic of the question:

* ``supplement_articles``: whole articles added to the LLM context, so a
  worker asking about unpaid wages also gets the dispute-resolution articles
  and an employer asking about discipline gets the procedure.
* ``guide_for``: a fixed card shown under the answer (no LLM): where a worker
  can get help, or the steps and document contents an employer must follow.
  Every line names its article; ``tests/test_role_guide.py`` checks the facts
  against the article text.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

WORKER, EMPLOYER = "worker", "employer"

# Measured on docs/eval/routing_set.json (python docs/eval/eval_routing.py).
# "dispute" means a right may have been breached, not merely that the question
# names discipline or termination: those are procedures an employer asks about.
_TOPICS = {
    "dispute": re.compile(
        r"nợ lương|không trả|chưa trả|chậm trả|trả thiếu|cắt (giảm )?lương|trừ lương|giảm lương|phạt tiền"
        r"|giữ (bằng|bản chính|bản gốc|giấy tờ)|(tôi|em|mình) bị|đuổi việc|(?<!\w)oan\b"
        r"|tranh chấp|khiếu nại|tố cáo|khởi kiện|tòa án|ra tòa|hòa giải|vi phạm|trái pháp luật"
        r"|không đóng bảo hiểm|quấy rối|(?<!\w)ép\b|bắt (tôi|em|mình)|đúng luật không|có đúng không"
    ),
    "discipline": re.compile(
        r"kỷ luật|sa thải|khiển trách|cách chức|kéo dài thời hạn nâng lương|tạm đình chỉ|phạt tiền"
    ),
    "rules": re.compile(r"nội quy"),
    "termination": re.compile(
        r"chấm dứt|cho nghỉ việc|cho thôi việc|đơn phương|cắt giảm (lao động|nhân sự|biên chế)"
        r"|mất việc|thôi việc|sa thải|đuổi việc|nghỉ việc(?! riêng)"
    ),
}


def topics_of(question: str) -> List[str]:
    """Topics found by keyword. Precise, but misses paraphrases ("nghỉ làm", "giải thể")."""
    text = unicodedata.normalize("NFC", question).lower()
    return [name for name, pattern in _TOPICS.items() if pattern.search(text)]


# Labelled example questions; a topic is also found when most of the nearest
# examples carry it. On the held-out questions of routing_set.json this lifts
# recall from 0.29 to 0.86 (dispute) and from 0 to 0.75 (termination).
_EXAMPLES_FILE = Path(__file__).with_name("topic_examples.json")
KNN_K = 3
# After a failure to embed the examples (provider down, out of credit), wait
# before trying again instead of re-sending 60 texts on every request.
_KNN_RETRY_SECONDS = 300
_knn_lock = threading.Lock()
_knn: Dict[str, Any] = {}


def _knn_topics(question: str) -> List[str]:
    import numpy as np

    from app.services.embeddings import embed_query, embed_texts

    with _knn_lock:
        if "matrix" not in _knn:
            if time.monotonic() < _knn.get("retry_at", 0.0):
                raise RuntimeError("topic examples failed recently")
            try:
                examples = json.loads(_EXAMPLES_FILE.read_text(encoding="utf-8"))["examples"]
                m = np.array(embed_texts([e["q"] for e in examples]), dtype=float)
            except Exception:
                _knn["retry_at"] = time.monotonic() + _KNN_RETRY_SECONDS
                raise
            _knn["matrix"] = m / np.linalg.norm(m, axis=1, keepdims=True)
            _knn["labels"] = [set(e["topics"]) for e in examples]
    q = np.array(embed_query(question), dtype=float)
    sims = _knn["matrix"] @ (q / np.linalg.norm(q))
    nearest = [_knn["labels"][i] for i in np.argsort(-sims)[:KNN_K]]
    return [t for t in _TOPICS if sum(t in labels for labels in nearest) * 2 > KNN_K]


def detect_topics(question: str) -> List[str]:
    """Keyword topics plus nearest-example topics; keywords only if embedding fails."""
    found = set(topics_of(question))
    try:
        found.update(_knn_topics(question))
    except Exception:
        logger.warning("Topic examples unavailable; using keywords only", exc_info=True)
    return [t for t in _TOPICS if t in found]


# Articles added to the context, by role and topic, in priority order.
_SUPPLEMENTS = {
    WORKER: [("dispute", [187, 190]), ("discipline", [131])],
    EMPLOYER: [("discipline", [122, 123]), ("rules", [118, 119]), ("termination", [37, 41])],
}
MAX_SUPPLEMENTS = 3


def supplement_articles(audience: Optional[str], topics: List[str], present: List[int]) -> List[int]:
    """Article numbers to add to the context, skipping those already retrieved."""
    out: List[int] = []
    for topic, numbers in _SUPPLEMENTS.get(audience or "", []):
        if topic not in topics:
            continue
        for n in numbers:
            if n not in present and n not in out:
                out.append(n)
    return out[:MAX_SUPPLEMENTS]


@dataclass
class GuideItem:
    text: str
    dieu: Optional[int] = None
    # Phrases that must appear in the article (checked by the tests).
    check: List[str] = field(default_factory=list)


@dataclass
class Guide:
    key: str
    title: str
    items: List[GuideItem]
    # Text that is not from the indexed law, said so in the UI.
    note: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        for item in d["items"]:
            item.pop("check")
        return d


GUIDES: Dict[str, Guide] = {
    "worker_help": Guide(
        key="worker_help",
        title="Nếu quyền lợi của bạn bị vi phạm",
        items=[
            GuideItem(
                "Nhờ tổ chức đại diện người lao động tại cơ sở (công đoàn) đại diện bạn "
                "khi giải quyết khiếu nại, tranh chấp, nếu bạn ủy quyền.",
                178, ["giải quyết khiếu nại, tranh chấp lao động cá nhân khi được người lao động ủy quyền"],
            ),
            GuideItem(
                "Gửi khiếu nại, tố cáo về lao động tới Thanh tra lao động.",
                214, ["giải quyết khiếu nại, tố cáo về lao động"],
            ),
            GuideItem(
                "Yêu cầu hòa giải viên lao động hòa giải. Đây là bước bắt buộc trước khi đến "
                "Hội đồng trọng tài hoặc Tòa án, trừ một số tranh chấp như bị sa thải, bị đơn "
                "phương chấm dứt hợp đồng, bồi thường, trợ cấp khi chấm dứt hợp đồng. "
                "Hòa giải phải kết thúc trong 05 ngày làm việc.",
                188, ["thủ tục hòa giải", "sa thải", "05 ngày làm việc"],
            ),
            GuideItem(
                "Nếu hòa giải không thành: yêu cầu Hội đồng trọng tài lao động hoặc Tòa án nhân dân giải quyết.",
                187, ["Hội đồng trọng tài lao động", "Tòa án nhân dân"],
            ),
            GuideItem(
                "Thời hiệu tính từ ngày phát hiện vi phạm: 06 tháng để yêu cầu hòa giải viên, "
                "09 tháng với Hội đồng trọng tài, 01 năm với Tòa án.",
                190, ["06 tháng", "09 tháng", "01 năm"],
            ),
        ],
        note=(
            "Trợ giúp pháp lý miễn phí: người thuộc diện được trợ giúp (ví dụ người thuộc hộ nghèo, "
            "người có công với cách mạng) có thể liên hệ Trung tâm trợ giúp pháp lý nhà nước ở tỉnh, "
            "thành phố. Thông tin này theo Luật Trợ giúp pháp lý, không có trong văn bản đang tra cứu."
        ),
    ),
    "employer_discipline": Guide(
        key="employer_discipline",
        title="Thủ tục xử lý kỷ luật đúng luật",
        items=[
            GuideItem("Chứng minh được lỗi của người lao động.", 122, ["chứng minh được lỗi"]),
            GuideItem(
                "Có sự tham gia của tổ chức đại diện người lao động tại cơ sở mà người lao động là thành viên.",
                122, ["tổ chức đại diện người lao động tại cơ sở"],
            ),
            GuideItem(
                "Người lao động phải có mặt, có quyền tự bào chữa, nhờ luật sư hoặc tổ chức đại diện bào chữa.",
                122, ["có mặt", "tự bào chữa", "luật sư"],
            ),
            GuideItem("Lập biên bản việc xử lý kỷ luật.", 122, ["ghi thành biên bản"]),
            GuideItem(
                "Không xử lý khi người lao động đang nghỉ ốm đau, bị tạm giữ, tạm giam, mang thai, "
                "nghỉ thai sản hoặc nuôi con dưới 12 tháng tuổi.",
                122, ["Nghỉ ốm đau", "tạm giữ, tạm giam", "mang thai", "nuôi con dưới"],
            ),
            GuideItem(
                "Một hành vi chỉ áp dụng một hình thức kỷ luật.",
                122, ["Không được áp dụng nhiều hình thức xử lý kỷ luật lao động đối với một"],
            ),
            GuideItem(
                "Ban hành quyết định trong thời hiệu: 06 tháng từ ngày vi phạm; 12 tháng nếu liên quan "
                "tài chính, tài sản, bí mật công nghệ, bí mật kinh doanh.",
                123, ["06 tháng", "12 tháng", "ban hành quyết định xử lý kỷ luật"],
            ),
        ],
        note=(
            "Mẫu biên bản, quyết định kỷ luật: Bộ luật giao Chính phủ quy định trình tự, thủ tục "
            "(Điều 122 khoản 6); biểu mẫu nằm ở văn bản hướng dẫn, chưa có trong kho tài liệu. "
            "Danh sách trên là những gì hồ sơ kỷ luật phải thể hiện."
        ),
    ),
    "employer_rules": Guide(
        key="employer_rules",
        title="Nội quy lao động: nội dung bắt buộc và đăng ký",
        items=[
            GuideItem(
                "Từ 10 người lao động trở lên: nội quy phải bằng văn bản và đăng ký tại cơ quan chuyên môn "
                "về lao động thuộc Ủy ban nhân dân cấp tỉnh.",
                119, ["10 người lao động trở lên", "Ủy ban nhân dân"],
            ),
            GuideItem("Nộp hồ sơ đăng ký trong 10 ngày kể từ ngày ban hành nội quy.", 119, ["10 ngày"]),
            GuideItem(
                "Nội dung chủ yếu: thời giờ làm việc, nghỉ ngơi; trật tự nơi làm việc; an toàn, vệ sinh "
                "lao động; phòng, chống quấy rối tình dục; bảo vệ tài sản, bí mật kinh doanh, công nghệ, "
                "sở hữu trí tuệ; tạm thời chuyển người lao động làm việc khác; hành vi vi phạm và hình thức "
                "kỷ luật; trách nhiệm vật chất; người có thẩm quyền xử lý kỷ luật.",
                118, ["Thời giờ làm việc", "quấy rối tình dục", "Trách nhiệm vật chất"],
            ),
            GuideItem(
                "Tham khảo ý kiến tổ chức đại diện người lao động tại cơ sở (nếu có) trước khi ban hành, sửa đổi.",
                118, ["tham khảo ý kiến"],
            ),
            GuideItem(
                "Thông báo đến người lao động; niêm yết nội dung chính ở nơi cần thiết.",
                118, ["thông báo đến người lao động"],
            ),
            GuideItem(
                "Hồ sơ đăng ký: văn bản đề nghị; nội quy; văn bản góp ý của tổ chức đại diện (nếu có); "
                "các văn bản về kỷ luật, trách nhiệm vật chất (nếu có).",
                120, ["Văn bản đề nghị đăng ký nội quy lao động"],
            ),
        ],
        note=(
            "Danh sách nội dung trên dùng làm khung soạn nội quy. Mẫu chi tiết theo văn bản hướng dẫn "
            "của Chính phủ (Điều 118 khoản 5), chưa có trong kho tài liệu."
        ),
    ),
    "employer_termination": Guide(
        key="employer_termination",
        title="Chấm dứt hợp đồng: thủ tục và rủi ro",
        items=[
            GuideItem(
                "Không được đơn phương chấm dứt khi người lao động đang điều trị ốm đau, tai nạn, bệnh "
                "nghề nghiệp; đang nghỉ hằng năm, nghỉ việc riêng được đồng ý; lao động nữ mang thai, "
                "nghỉ thai sản, nuôi con dưới 12 tháng tuổi (có ngoại lệ, xem Điều 37).",
                37, ["nghỉ hằng năm", "mang thai"],
            ),
            GuideItem("Báo trước đúng thời hạn theo loại hợp đồng.", 36, ["báo trước"]),
            GuideItem(
                "Thanh toán đầy đủ trong 14 ngày làm việc kể từ ngày chấm dứt (một số trường hợp được kéo "
                "dài, không quá 30 ngày); hoàn thành xác nhận thời gian đóng bảo hiểm, trả lại giấy tờ đã giữ.",
                48, ["14 ngày làm việc", "30 ngày", "bảo hiểm xã hội"],
            ),
            GuideItem(
                "Rủi ro nếu trái pháp luật: nhận người lao động trở lại, trả lương và đóng bảo hiểm cho "
                "những ngày không được làm việc, trả thêm ít nhất 02 tháng tiền lương; vi phạm thời hạn báo "
                "trước thì trả tiền lương những ngày không báo trước.",
                41, ["nhận người lao động trở lại", "02 tháng", "không báo trước"],
            ),
        ],
        note="Mẫu thông báo, quyết định chấm dứt hợp đồng không có trong kho tài liệu.",
    ),
}

_EMPLOYER_GUIDE_BY_TOPIC = [
    ("discipline", "employer_discipline"),
    ("rules", "employer_rules"),
    ("termination", "employer_termination"),
]


# Topics where a worker's rights may be at stake: the help card fits these,
# not a question about annual leave or overtime pay rates.
_WORKER_HELP_TOPICS = {"dispute", "discipline", "termination"}


def guide_for(audience: Optional[str], topics: List[str]) -> Optional[Dict[str, Any]]:
    """Card to show under a generated answer, or None."""
    if audience == WORKER:
        return GUIDES["worker_help"].to_dict() if _WORKER_HELP_TOPICS & set(topics) else None
    if audience == EMPLOYER:
        for topic, key in _EMPLOYER_GUIDE_BY_TOPIC:
            if topic in topics:
                return GUIDES[key].to_dict()
    return None
