import unittest

from ai_localization_factory.adapters.base import ExtractedMessage
from ai_localization_factory.build_optimizer import plan_build
from ai_localization_factory.config import BuildPolicy
from ai_localization_factory.incremental import MessageDiff


class BuildOptimizerTests(unittest.TestCase):
    def test_skips_build_when_no_changes_or_external_overlay_is_sufficient(self):
        policy = BuildPolicy("localization-only", False)
        self.assertFalse(plan_build(MessageDiff((), (), (), ()), policy).run_app_build)
        changed = MessageDiff((ExtractedMessage("k", "x", "x.json"),), (), (), ())
        self.assertFalse(plan_build(changed, policy).run_app_build)

    def test_refuses_unapproved_adapter_build_and_allows_explicit_requirement(self):
        changed = MessageDiff((ExtractedMessage("k", "x", "x.json"),), (), (), ())
        blocked = plan_build(changed, BuildPolicy("localization-only", False), adapter_requires_build=True)
        self.assertFalse(blocked.run_app_build)
        allowed = plan_build(changed, BuildPolicy("adapter-required", True), adapter_requires_build=True)
        self.assertTrue(allowed.run_app_build)


if __name__ == "__main__":
    unittest.main()
