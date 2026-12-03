import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from modules.course_runner import CourseOutcome
from modules.fusion_ai_study import (
    classify_resource_kind,
    parse_resource_text_progress,
    parse_video_clock,
    is_fusion_ai_study_url,
    run_fusion_ai_study_course,
)
from modules.lesson_navigation import (
    FUSION_CATALOG,
    WISDOM_MOOC_CATALOG,
    catalog_candidates,
)
from modules.progress import format_clock, format_overall_progress


class FusionAiStudyPureTests(unittest.TestCase):
    def test_detects_fusion_ai_study_urls(self):
        self.assertTrue(
            is_fusion_ai_study_url(
                "https://fusioncourseh5.zhihuishu.com/stuStudy/aiStudy?darkMode=0&recruitAndCourseId=123"
            )
        )
        self.assertFalse(
            is_fusion_ai_study_url(
                "https://fusioncourseh5.zhihuishu.com/stuStudy/index?recruitAndCourseId=123"
            )
        )
        self.assertFalse(
            is_fusion_ai_study_url(
                "https://ai-smart-course-student-pro.zhihuishu.com/singleCourse/knowledgeStudy/1/2"
            )
        )

    def test_parses_resource_text_progress(self):
        self.assertEqual(parse_resource_text_progress("必学 2/2"), 100)
        self.assertEqual(parse_resource_text_progress("必学 1/2"), 50)
        self.assertEqual(parse_resource_text_progress("必学 0/2"), 0)
        self.assertIsNone(parse_resource_text_progress(""))

    def test_parses_video_clock(self):
        self.assertEqual(parse_video_clock("00:07:26"), 446)
        self.assertEqual(parse_video_clock("12:34"), 754)
        self.assertIsNone(parse_video_clock("invalid"))

    def test_classifies_resource_kind(self):
        self.assertEqual(
            classify_resource_kind("file-type file-video", "第一章.mp4", "00:07:26"),
            "video",
        )
        self.assertEqual(
            classify_resource_kind("file-type file-ppt", "第一章.pptx", ""),
            "ppt",
        )
        self.assertEqual(
            classify_resource_kind("file-type file-pdf", "扩展阅读.pdf", ""),
            "doc",
        )

    def test_catalog_candidates_include_wisdom_mooc_and_fusion(self):
        self.assertIs(
            catalog_candidates("https://wisdom-mooc.zhihuishu.com/study/index")[0],
            WISDOM_MOOC_CATALOG,
        )
        self.assertIs(
            catalog_candidates("https://fusioncourseh5.zhihuishu.com/x")[0],
            FUSION_CATALOG,
        )

    def test_formats_clock_and_overall_progress(self):
        self.assertEqual(format_clock(0), "00:00")
        self.assertEqual(format_clock(446), "07:26")
        self.assertEqual(format_clock(3665), "1:01:05")

        bar = format_overall_progress(3, 110, 50, label="视频", detail="09:21/18:43", width=10)
        self.assertIn("总进度 3/110(2%)", bar)
        self.assertIn("视频 |█████     | 50%", bar)
        self.assertIn("09:21/18:43", bar)

        bar_limit = format_overall_progress(10, 20, 100, label="文档", limit_left=12.34, width=10)
        self.assertIn("总进度 10/20(50%)", bar_limit)
        self.assertIn("剩12.3m", bar_limit)


class FusionAiStudyRunnerTests(unittest.IsolatedAsyncioTestCase):
    async def test_runs_pending_lessons_and_skips_completed_resources(self):
        page = Mock()
        page.set_default_timeout = Mock()
        page.wait_for_selector = AsyncMock()
        page.wait_for_timeout = AsyncMock()
        config = SimpleNamespace(limitMaxTime=0, limitSpeed=1.0, soundOff=True)
        logger = Mock()
        playback_enabled = asyncio.Event()

        lessons = [
            {"index": 0, "hour": "1.1", "title": "已完成", "label": "1.1 已完成", "progress": 100, "res_text": "必学 2/2", "active": False},
            {"index": 1, "hour": "2.1", "title": "待学课时", "label": "2.1 待学课时", "progress": 50, "res_text": "必学 1/2", "active": False},
        ]
        resources = [
            {"index": 0, "data_id": "111", "name": "课件.pptx", "file_type": "file-ppt", "video_time": "", "duration_seconds": None, "finished": True, "active": True, "kind": "ppt"},
            {"index": 1, "data_id": "222", "name": "视频.mp4", "file_type": "file-video", "video_time": "00:05:00", "duration_seconds": 300, "finished": False, "active": False, "kind": "video"},
            {"index": 2, "data_id": "333", "name": "讲义.pptx", "file_type": "file-ppt", "video_time": "", "duration_seconds": None, "finished": False, "active": False, "kind": "ppt"},
        ]

        watch_mock = AsyncMock(return_value=(0.0, True, False))
        doc_mock = AsyncMock(return_value=True)

        with patch("modules.fusion_ai_study._wait_for_lesson_catalog", AsyncMock()), \
             patch("modules.fusion_ai_study.dismiss_ai_study_popups", AsyncMock(return_value=[])), \
             patch("modules.fusion_ai_study.collect_ai_study_lessons", AsyncMock(return_value=lessons)), \
             patch("modules.fusion_ai_study.get_lesson_progress_by_index", AsyncMock(return_value=50)), \
             patch("modules.fusion_ai_study.select_ai_study_lesson", AsyncMock(return_value=True)) as select_mock, \
             patch("modules.fusion_ai_study.list_ai_study_resources", AsyncMock(return_value=resources)), \
             patch("modules.fusion_ai_study.is_ai_study_resource_finished", AsyncMock(return_value=False)), \
             patch("modules.fusion_ai_study.activate_ai_study_resource", AsyncMock(return_value=True)) as act_mock, \
             patch("modules.fusion_ai_study.watch_ai_study_video", watch_mock), \
             patch("modules.fusion_ai_study.complete_ai_study_document", doc_mock):
            outcome = await run_fusion_ai_study_course(page, config, logger, playback_enabled)

        self.assertIs(outcome, CourseOutcome.COMPLETED)
        select_mock.assert_awaited_once_with(page, 1, logger)
        self.assertEqual(act_mock.await_count, 2)
        watch_mock.assert_awaited_once()
        doc_mock.assert_awaited_once_with(
            page,
            2,
            "讲义.pptx",
            logger,
            data_id="333",
            completed_lessons=1,
            total_lessons=2,
        )

    async def test_skips_sibling_lesson_completed_by_shared_resource(self):
        page = Mock()
        page.set_default_timeout = Mock()
        page.wait_for_selector = AsyncMock()
        page.wait_for_timeout = AsyncMock()
        config = SimpleNamespace(limitMaxTime=0, limitSpeed=1.25, soundOff=True)
        logger = Mock()
        playback_enabled = asyncio.Event()

        lessons = [
            {"index": 0, "hour": "2.1.1", "title": "第一节", "label": "2.1.1 第一节", "progress": 50, "res_text": "必学 1/2", "active": False},
            {"index": 1, "hour": "2.1.2", "title": "第二节", "label": "2.1.2 第二节", "progress": 50, "res_text": "必学 1/2", "active": False},
        ]
        resources = [
            {"index": 0, "data_id": "78780853", "name": "第一章第一节.mp4", "file_type": "file-video", "video_time": "00:18:43", "duration_seconds": 1123, "finished": False, "active": False, "kind": "video"},
        ]

        select_mock = AsyncMock(return_value=True)
        with patch("modules.fusion_ai_study._wait_for_lesson_catalog", AsyncMock()), \
             patch("modules.fusion_ai_study.dismiss_ai_study_popups", AsyncMock(return_value=[])), \
             patch("modules.fusion_ai_study.collect_ai_study_lessons", AsyncMock(return_value=lessons)), \
             patch("modules.fusion_ai_study.get_lesson_progress_by_index", AsyncMock(side_effect=[50, 100])), \
             patch("modules.fusion_ai_study.select_ai_study_lesson", select_mock), \
             patch("modules.fusion_ai_study.list_ai_study_resources", AsyncMock(return_value=resources)), \
             patch("modules.fusion_ai_study.is_ai_study_resource_finished", AsyncMock(return_value=False)), \
             patch("modules.fusion_ai_study.activate_ai_study_resource", AsyncMock(return_value=True)), \
             patch("modules.fusion_ai_study.watch_ai_study_video", AsyncMock(return_value=(0.0, True, False))):
            outcome = await run_fusion_ai_study_course(page, config, logger, playback_enabled)

        self.assertIs(outcome, CourseOutcome.COMPLETED)
        select_mock.assert_awaited_once_with(page, 0, logger)

    async def test_stops_when_time_limit_reached(self):
        page = Mock()
        page.set_default_timeout = Mock()
        page.wait_for_selector = AsyncMock()
        page.wait_for_timeout = AsyncMock()
        config = SimpleNamespace(limitMaxTime=1, limitSpeed=1.0, soundOff=True)
        logger = Mock()
        playback_enabled = asyncio.Event()

        lessons = [
            {"index": 0, "hour": "1.1", "title": "待学", "label": "1.1 待学", "progress": 0, "res_text": "必学 0/1", "active": False},
        ]
        resources = [
            {"index": 0, "data_id": "100", "name": "视频.mp4", "file_type": "file-video", "video_time": "00:05:00", "duration_seconds": 300, "finished": False, "active": False, "kind": "video"},
        ]

        with patch("modules.fusion_ai_study._wait_for_lesson_catalog", AsyncMock()), \
             patch("modules.fusion_ai_study.dismiss_ai_study_popups", AsyncMock(return_value=[])), \
             patch("modules.fusion_ai_study.collect_ai_study_lessons", AsyncMock(return_value=lessons)), \
             patch("modules.fusion_ai_study.get_lesson_progress_by_index", AsyncMock(return_value=0)), \
             patch("modules.fusion_ai_study.select_ai_study_lesson", AsyncMock(return_value=True)), \
             patch("modules.fusion_ai_study.list_ai_study_resources", AsyncMock(return_value=resources)), \
             patch("modules.fusion_ai_study.is_ai_study_resource_finished", AsyncMock(return_value=False)), \
             patch("modules.fusion_ai_study.activate_ai_study_resource", AsyncMock(return_value=True)), \
             patch("modules.fusion_ai_study.watch_ai_study_video", AsyncMock(return_value=(0.0, False, True))):
            outcome = await run_fusion_ai_study_course(page, config, logger, playback_enabled)

        self.assertIs(outcome, CourseOutcome.TIME_LIMIT)


if __name__ == "__main__":
    unittest.main()
