
from django.urls import path

from .views import (
    ProductReviewListView,
    ProductReviewCreateView,
    ProductReviewEligibilityView,
    ReviewInvitationSubmitView,
    ReviewInvitationView
)

urlpatterns = [
    path(
        "products/<slug:slug>/reviews/",
        ProductReviewListView.as_view(),
        name="product-review-list",
    ),
    path(
        "products/<slug:slug>/reviews/create/",
        ProductReviewCreateView.as_view(),
        name="product-review-create",
    ),
    path(
        "products/<slug:slug>/reviews/eligibility/",
        ProductReviewEligibilityView.as_view(),
        name="product-review-eligibility",
    ),

     # Public review invitation endpoints
    path(
        "review-invitations/<str:token>/",
        ReviewInvitationView.as_view(),
        name="review-invitation-detail",
    ),
    path(
        "review-invitations/<str:token>/submit/",
        ReviewInvitationSubmitView.as_view(),
        name="review-invitation-submit",
    ),
]
