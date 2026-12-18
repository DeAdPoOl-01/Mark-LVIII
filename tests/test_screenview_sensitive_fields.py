"""Accessibility snapshots must never expose sensitive non-password fields."""

import unittest
from unittest.mock import patch
from types import SimpleNamespace

from core import screenact, screenview


class _Info:
    def __init__(self, name="Card number", automation_id="", value="4111111111111111",
                 password=False, help_text="", focused=False):
        self.rectangle = SimpleNamespace(left=10, top=10, right=210, bottom=50)
        self.visible = True
        self.name = name
        self.control_type = "Edit"
        self.enabled = True
        self.automation_id = automation_id
        self.help_text = help_text
        self.has_keyboard_focus = focused
        self.rich_text = value
        self.element = SimpleNamespace(CurrentIsPassword=password)


class ScreenviewSensitiveFieldTests(unittest.TestCase):
    def test_financial_and_identity_field_labels_are_sensitive(self):
        for label in (
            "Card number",
            "Credit card",
            "CVV",
            "Bank account number",
            "Verification code",
            "Номер карты",
            "Код подтверждения",
            "Tasdiqlash kodi",
            "JSHSHIR",
            "API key",
            "Private key",
            "Recovery phrase",
            "Seed phrase",
            "Ключ доступа",
            "Maxfiy kalit",
        ):
            with self.subTest(label=label):
                self.assertTrue(screenview._is_sensitive_field_hint(label))

    def test_sensitive_uia_field_value_is_not_exposed(self):
        element = screenview._element_from_uia(_Info(), eid=1, depth=1, scale=1.0)
        self.assertIsNotNone(element)
        self.assertTrue(element.protected)
        self.assertEqual(element.value, "")

    def test_sensitive_automation_id_is_also_redacted(self):
        info = _Info(name="Edit", automation_id="cc-number")
        element = screenview._element_from_uia(info, eid=2, depth=1, scale=1.0)
        self.assertIsNotNone(element)
        self.assertTrue(element.protected)
        self.assertEqual(element.value, "")

    def test_operating_system_password_flag_remains_protected(self):
        info = _Info(name="Edit", automation_id="input-1", password=True)
        element = screenview._element_from_uia(info, eid=3, depth=1, scale=1.0)
        self.assertIsNotNone(element)
        self.assertTrue(element.protected)
        self.assertEqual(element.value, "")

    def test_uia_keyboard_focus_is_preserved_for_active_field_checks(self):
        info = _Info(name="Search", automation_id="search-box", value="cats", focused=True)
        element = screenview._element_from_uia(info, eid=6, depth=1, scale=1.0)
        self.assertIsNotNone(element)
        self.assertTrue(element.focused)

    def test_ordinary_edit_field_value_remains_available(self):
        info = _Info(name="Search", automation_id="search-box", value="cats")
        element = screenview._element_from_uia(info, eid=4, depth=1, scale=1.0)
        self.assertIsNotNone(element)
        self.assertFalse(element.protected)
        self.assertEqual(element.value, "cats")

    def test_coordinate_typing_cannot_bypass_protected_field_guard(self):
        protected = screenview.Element(
            eid=10, role=screenview.ROLE_EDIT, name="Card number", value="",
            left=10, top=10, width=200, height=40, protected=True,
        )
        view = SimpleNamespace(degraded=False, elements=[protected])
        point = screenact.Point(20, 20, origin="vision")
        with patch.object(screenview, "look", return_value=view):
            target, refusal = screenact._resolve(point, "type", for_typing=True)
        self.assertIsNone(target)
        self.assertIsNotNone(refusal)
        self.assertIn("secret field", refusal.error)

    def test_coordinate_typing_fails_closed_when_accessibility_is_degraded(self):
        view = SimpleNamespace(degraded=True, elements=[])
        point = screenact.Point(20, 20, origin="vision")
        with patch.object(screenview, "look", return_value=view):
            target, refusal = screenact._resolve(point, "type", for_typing=True)
        self.assertIsNone(target)
        self.assertIsNotNone(refusal)
        self.assertIn("cannot be verified", refusal.error)

    def test_install_and_save_buttons_are_classified_as_risky(self):
        for label in ("Install application", "Save changes", "Overwrite file", "Установить приложение", "Share document"):
            target = screenview.Element(
                eid=30, role=screenview.ROLE_BUTTON, name=label, value="",
                left=10, top=10, width=100, height=40,
            )
            with self.subTest(label=label):
                self.assertTrue(screenact._requires_click_confirmation(target))

    def test_screenact_refuses_risky_element_click_without_confirmation(self):
        target = screenview.Element(
            eid=20, role=screenview.ROLE_BUTTON, name="Delete account", value="",
            left=10, top=10, width=100, height=40,
        )
        result = screenact.click(target)
        self.assertFalse(result.ok)
        self.assertIn("confirmation-gated", result.error)

    def test_screenact_refuses_coordinate_click_without_confirmation(self):
        target = screenact.Point(100, 100, origin="vision")
        result = screenact.click(target)
        self.assertFalse(result.ok)
        self.assertIn("confirmation-gated", result.error)

    def test_screenact_rejects_direct_enter_and_destructive_shortcuts(self):
        for shortcut in ("enter", "delete", "alt+f4", "ctrl+w", "win+r", "ctrl+alt+t", "ctrl+s", "ctrl+v", "ctrl+r", "alt+left", "f5"):
            with self.subTest(shortcut=shortcut):
                with (
                    patch.object(screenact, "available", return_value=(True, "")),
                    patch.object(screenact, "_self_has_keyboard", return_value=False),
                ):
                    result = screenact.press(shortcut)
                self.assertFalse(result.ok)
                self.assertIn("confirmation-gated", result.error)

    def test_screenact_targetless_typing_refuses_a_focused_secret_field(self):
        view = SimpleNamespace(
            degraded=False,
            elements=[SimpleNamespace(focused=True, protected=True, role=screenview.ROLE_EDIT)],
        )
        with (
            patch.object(screenact, "available", return_value=(True, "")),
            patch.object(screenact, "_self_has_keyboard", return_value=False),
            patch.object(screenview, "look", return_value=view),
        ):
            result = screenact.type_text("secret-value")
        self.assertFalse(result.ok)
        self.assertIn("user must type into it manually", result.error)

    def test_screenact_targetless_typing_refuses_unverifiable_focus(self):
        view = SimpleNamespace(degraded=True, elements=[])
        with (
            patch.object(screenact, "available", return_value=(True, "")),
            patch.object(screenact, "_self_has_keyboard", return_value=False),
            patch.object(screenview, "look", return_value=view),
        ):
            result = screenact.type_text("ordinary text")
        self.assertFalse(result.ok)
        self.assertIn("cannot be verified", result.error)

    def test_screenact_refuses_to_type_into_a_sensitive_field(self):
        element = screenview._element_from_uia(_Info(), eid=5, depth=1, scale=1.0)
        point, refusal = screenact._resolve(element, "type", for_typing=True)
        self.assertIsNone(point)
        self.assertIsNotNone(refusal)
        self.assertIn("user has to type", refusal.error)


if __name__ == "__main__":
    unittest.main()
