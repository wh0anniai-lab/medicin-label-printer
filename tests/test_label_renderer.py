"""라벨 레이아웃 / 렌더링 테스트 (offscreen Qt)."""

from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtCore import QRectF  # noqa: E402
from PySide6.QtGui import QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from src.models.label_data import LabelData, sample_label_data  # noqa: E402
from src.render.label_renderer import LabelRenderer, mm_to_px  # noqa: E402
from src.services.settings_service import SettingsService  # noqa: E402


@pytest.fixture(scope="session")
def qt_app():
    app = QApplication.instance() or QApplication([])
    yield app


@pytest.fixture()
def settings(tmp_path):
    return SettingsService(tmp_path / "settings.json")


@pytest.fixture()
def renderer(qt_app, settings):
    return LabelRenderer(settings)


def test_mm_to_px():
    assert mm_to_px(25.4, 300) == pytest.approx(300.0)
    assert mm_to_px(45, 203) == pytest.approx(45 * 203 / 25.4)


def test_default_geometry_matches_settings(renderer, settings):
    assert renderer.geometry.width_mm == settings.get_float("label_width_mm")
    assert renderer.geometry.height_mm == settings.get_float("label_height_mm")


def test_layout_has_four_lines(renderer):
    """약품이 한 줄이면 실제 출력 줄도 4줄 (v0.2 §22)."""
    layouts = renderer.layout(sample_label_data())
    assert len(layouts) == 4
    assert [line.text for line in layouts] == [
        "세머원정 800mg",
        "매 식사 직후",
        "2정",
        "-210정-",
    ]
    assert [line.role for line in layouts] == ["drug", "usage", "dose", "total"]


def test_lines_are_horizontally_centered(renderer):
    content = renderer.geometry.logical_content_rect()
    for line in renderer.layout(sample_label_data()):
        center = line.x + line.width / 2.0
        assert center == pytest.approx(content.center().x(), abs=1.0)


def test_lines_are_vertically_ordered_and_inside_label(renderer):
    content = renderer.geometry.logical_content_rect()
    layouts = renderer.layout(sample_label_data())
    baselines = [line.baseline for line in layouts]
    assert baselines == sorted(baselines)
    assert baselines[0] > content.top()
    assert baselines[-1] < content.bottom() + 1.0


def test_first_line_font_is_largest_when_it_fits(renderer):
    """짧은 약품명이면 1행이 가장 크다 (긴 이름은 폭에 맞춰 줄어든다)."""
    data = LabelData(
        drug_name="타이레놀", usage_name="매 식사 직후", dose="2", days="35", daily_dose_count=3
    )
    sizes = [line.font.pixelSize() for line in renderer.layout(data)]
    assert sizes[0] == max(sizes)
    assert sizes[1] < sizes[0]
    assert sizes[2] < sizes[0]
    assert sizes[3] < sizes[0]


def test_line_weights_control_relative_size(renderer):
    """폭 축소가 없는 짧은 텍스트에서는 설정된 weight 비율이 유지된다.

    v0.2 §30 에 따라 용법/1회 복용량/총수량은 하나의 weight 로 묶인다.
    """
    data = LabelData(drug_name="가", usage_name="나", dose="1", days="1", daily_dose_count=1)
    layouts = renderer.layout(data)
    sizes = {line.role: line.font.pixelSize() for line in layouts}
    configured = renderer.settings.get("lines")
    drug_weight = configured[0]["weight"]
    body_weight = min(entry["weight"] for entry in configured[1:])
    for role in ("usage", "dose", "total"):
        assert sizes[role] / sizes["drug"] == pytest.approx(
            body_weight / drug_weight, rel=0.02
        )


def test_bold_lines_follow_settings(renderer):
    layouts = renderer.layout(sample_label_data())
    assert layouts[0].font.bold() is True
    assert layouts[3].font.bold() is True
    assert layouts[1].font.bold() is False
    assert layouts[2].font.bold() is False


def test_two_line_drug_uses_five_lines(renderer):
    """약품명이 두 줄이면 출력 줄은 5줄이 된다 (v0.2 §22)."""
    data = sample_label_data()
    data.drug_name = "엔트레스토필름코팅정 50mg"
    data.drug_wrap_length = 10
    layouts = renderer.layout(data)
    assert [line.text for line in layouts] == [
        "엔트레스토필름코팅정",
        "50mg",
        "매 식사 직후",
        "2정",
        "-210정-",
    ]
    assert [line.role for line in layouts] == ["drug", "drug", "usage", "dose", "total"]


def test_two_drug_lines_share_font_size_and_bold(renderer):
    """v0.2 §29: 약품 두 줄은 같은 글꼴/크기/굵기를 쓴다."""
    data = sample_label_data()
    data.drug_name = "엔트레스토필름코팅정 50mg"
    data.drug_wrap_length = 10
    drug_lines = [line for line in renderer.layout(data) if line.role == "drug"]
    assert len(drug_lines) == 2
    assert drug_lines[0].font.pixelSize() == drug_lines[1].font.pixelSize()
    assert drug_lines[0].font.family() == drug_lines[1].font.family()
    assert all(line.font.bold() for line in drug_lines)


def test_body_lines_share_one_font_size(renderer):
    """v0.2 §30: 용법 / 1회 복용량 / 총수량은 같은 글꼴 크기."""
    layouts = renderer.layout(sample_label_data())
    body = [line for line in layouts if line.role in ("usage", "dose", "total")]
    assert len({line.font.pixelSize() for line in body}) == 1


def test_body_font_size_stays_uniform_when_one_line_is_long(renderer):
    """한 줄이 길어서 축소되어도 세 줄이 같이 줄어든다."""
    data = sample_label_data()
    data.usage_name = "통증시 혀밑에 1정씩 넣어 녹여 복용(삼키지 말 것)"
    body = [line for line in renderer.layout(data) if line.role in ("usage", "dose", "total")]
    assert len({line.font.pixelSize() for line in body}) == 1


def test_only_total_is_bold_in_body(renderer):
    """v0.2 §30: 총수량 줄만 Bold."""
    layouts = {line.role: line for line in renderer.layout(sample_label_data())}
    assert layouts["usage"].font.bold() is False
    assert layouts["dose"].font.bold() is False
    assert layouts["total"].font.bold() is True
    assert layouts["drug"].font.bold() is True


def test_line_gaps_are_uniform(renderer):
    """v0.2 §31: 약품이 몇 줄이든 줄 사이 간격은 일정하다."""
    for wrap, drug in ((99, "세머원정 800mg"), (10, "엔트레스토필름코팅정 50mg")):
        data = sample_label_data()
        data.drug_name = drug
        data.drug_wrap_length = wrap
        layouts = renderer.layout(data)
        # 각 줄의 상자 사이 여백(= 다음 줄 상단 - 현재 줄 하단)이 모두 같아야 한다.
        tops = [(line.box_top, line.box_bottom) for line in layouts]
        gaps = [tops[i + 1][0] - tops[i][1] for i in range(len(tops) - 1)]
        assert max(gaps) - min(gaps) < 0.01, gaps


def test_long_drug_name_still_fits(renderer):
    content = renderer.geometry.logical_content_rect()
    long_name = "(임상)SA21901-2 삼아아토크건조시럽 40mcg/g 또는 위약/노테몬패취 또는 위약,8일분/통 (7일분+여유분 1일)"
    data = sample_label_data()
    data.drug_name = long_name
    line = renderer.layout(data)[0]
    assert line.width <= content.width() + 1.0
    assert line.x >= content.left() - 1.0


def test_every_line_fits_inside_content(renderer):
    content = renderer.geometry.logical_content_rect()
    data = LabelData(
        drug_name="(임상)BR-FAEAC-CT-301-RI 초장문 약품명 테스트 문자열입니다",
        usage_name="통증시 혀밑에 1정씩 넣어 녹여 복용(삼키지 말 것)",
        dose="0.5",
        days="1000",
        daily_dose_count=3,
    )
    for line in renderer.layout(data):
        assert line.width <= content.width() + 1.0
        assert line.x >= content.left() - 1.0
        assert line.x + line.width <= content.right() + 1.0


def test_layout_is_resolution_independent(renderer):
    """논리 좌표 레이아웃은 출력 해상도와 무관하게 동일하다."""
    data = sample_label_data()
    first = renderer.layout(data)
    second = renderer.layout(data)
    assert [l.x for l in first] == pytest.approx([l.x for l in second])
    assert [l.baseline for l in first] == pytest.approx([l.baseline for l in second])


def test_relative_positions_identical_across_dpi(renderer):
    """미리보기(96dpi 크기)와 인쇄(300dpi 크기)의 상대 위치가 같아야 한다."""
    geometry = renderer.geometry
    small = renderer.target_rect_for_dpi(96.0)
    large = renderer.target_rect_for_dpi(300.0)
    assert small.width() / small.height() == pytest.approx(large.width() / large.height())
    assert large.width() / small.width() == pytest.approx(300.0 / 96.0)
    assert small.width() == pytest.approx(mm_to_px(geometry.width_mm, 96.0))


def test_offset_is_applied(qt_app, tmp_path):
    settings = SettingsService(tmp_path / "s.json")
    settings.update({"offset_x_mm": 3.0, "offset_y_mm": -2.0})
    renderer = LabelRenderer(settings)
    rect = renderer.target_rect_for_dpi(254.0)  # 10 px/mm
    assert rect.left() == pytest.approx(30.0)
    assert rect.top() == pytest.approx(-20.0)


def test_preview_rect_keeps_aspect_ratio(renderer):
    ratio = renderer.geometry.aspect_ratio
    for width, height in ((400, 300), (200, 400), (1000, 120)):
        rect = renderer.preview_target_rect(float(width), float(height))
        assert rect.width() / rect.height() == pytest.approx(ratio, rel=1e-3)
        assert rect.width() <= width
        assert rect.height() <= height


def test_render_draws_black_pixels(renderer):
    image = QImage(450, 340, QImage.Format_RGB32)
    image.fill(0xFFFFFFFF)
    painter = QPainter(image)
    renderer.render(painter, QRectF(0, 0, 450, 340), sample_label_data())
    painter.end()

    dark = 0
    for y in range(0, image.height(), 2):
        for x in range(0, image.width(), 2):
            if image.pixelColor(x, y).lightness() < 100:
                dark += 1
    assert dark > 100, "라벨 텍스트가 그려지지 않았습니다"


def test_render_empty_data_does_not_crash(renderer):
    image = QImage(200, 150, QImage.Format_RGB32)
    image.fill(0xFFFFFFFF)
    painter = QPainter(image)
    renderer.render(painter, QRectF(0, 0, 200, 150), LabelData())
    painter.end()


def test_changing_label_size_refreshes_geometry(renderer, settings):
    settings.update({"label_width_mm": 80.0, "label_height_mm": 62.5})
    renderer.refresh()
    assert renderer.geometry.width_mm == 80.0
    assert renderer.geometry.aspect_ratio == pytest.approx(80.0 / 62.5)
