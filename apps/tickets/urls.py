from django.urls import path
from . import views, engineering
from .support_drafts import SupportDraftView
from .screenshots import ScreenshotList, ScreenshotContent
from .comments import CommentList, CommentDetail, CommentImage

app_name = "tickets"
urlpatterns = [
    path("engineering/<int:pk>/comments/", CommentList.as_view(), name="engineering-comments"),
    path("engineering/comments/<int:pk>/", CommentDetail.as_view(), name="engineering-comment"),
    path("engineering/comment-images/<int:pk>/", CommentImage.as_view(), name="engineering-comment-image"),
    path("<int:pk>/screenshots/", ScreenshotList.as_view(), name="screenshots"),
    path("screenshots/<int:pk>/", ScreenshotContent.as_view(), name="screenshot-content"),
    path("engineering/<int:pk>/updates/", engineering.EngineeringUpdateView.as_view(), name="engineering-update"),
    path("<int:pk>/support-draft/", SupportDraftView.as_view(), name="support-draft"),
    path("<int:pk>/engineering-summary/", engineering.EngineeringSummary.as_view(), name="engineering-summary"),
    path("engineering/", engineering.EngineeringList.as_view(), name="engineering-list"),
    path("engineering/notifications/", engineering.EngineeringNotifications.as_view(), name="engineering-notifications"),
    path("engineering/<int:pk>/", engineering.EngineeringDetail.as_view(), name="engineering-detail"),
    path("", views.TicketList.as_view(), name="list"),
    path("<int:pk>/", views.TicketDetail.as_view(), name="detail"),
    path("<int:pk>/reply/", views.TicketReply.as_view(), name="reply"),
    path("<int:pk>/assignment/", views.TicketAssignment.as_view(), name="assignment"),
    path("assignees/", views.TicketAssignees.as_view(), name="assignees"),
    path("analytics/", views.TicketAnalytics.as_view(), name="analytics"),
    path("analytics/company/", views.CompanyAnalytics.as_view(), name="company-analytics"),
    path("analytics/members/<int:member_id>/", views.MemberTicketAnalytics.as_view(), name="member-analytics"),
    path("analytics/members/<int:member_id>/activity/", views.MemberActivity.as_view(), name="member-activity"),
    path("mailboxes/", views.MailboxList.as_view(), name="mailboxes"),
    path("mailboxes/<int:pk>/disconnect/", views.MailboxDisconnect.as_view(), name="disconnect"),
    path("gmail/connect/", views.GmailConnect.as_view(), name="connect"),
    path("gmail/callback/", views.GmailCallback.as_view(), name="callback"),
]
