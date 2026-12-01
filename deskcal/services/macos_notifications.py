"""Deliver course reminders through macOS Notification Center."""

import logging
import sys
from uuid import uuid4

from UserNotifications import (
    UNAuthorizationOptionAlert,
    UNAuthorizationOptionSound,
    UNMutableNotificationContent,
    UNNotificationRequest,
    UNNotificationSound,
    UNUserNotificationCenter,
)

logger = logging.getLogger(__name__)


def request_permission(on_granted=None) -> None:
    if not getattr(sys, "frozen", False):
        return

    def completed(granted, error):
        if error is not None:
            logger.warning("课程提醒权限请求失败：%s", error.localizedDescription())
        elif granted and on_granted is not None:
            on_granted()

    UNUserNotificationCenter.currentNotificationCenter().requestAuthorizationWithOptions_completionHandler_(
        UNAuthorizationOptionAlert | UNAuthorizationOptionSound, completed
    )


def show_reminder(title: str, message: str) -> None:
    def deliver():
        content = UNMutableNotificationContent.alloc().init()
        content.setTitle_(title)
        content.setBody_(message)
        content.setSound_(UNNotificationSound.defaultSound())
        request = UNNotificationRequest.requestWithIdentifier_content_trigger_(str(uuid4()), content, None)

        def completed(error):
            if error is not None:
                logger.warning("课程提醒发送失败：%s", error.localizedDescription())

        UNUserNotificationCenter.currentNotificationCenter().addNotificationRequest_withCompletionHandler_(
            request, completed
        )

    request_permission(deliver)
