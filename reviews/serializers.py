
from rest_framework import serializers
from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    username = serializers.SerializerMethodField()

    is_verified_purchase = serializers.BooleanField(
        read_only=True,
    )

    class Meta:
        model = Review
        fields = [
            "id",
            "product",
            "username",
            "rating",
            "title",
            "comment",
            "is_verified_purchase",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "product",
            "username",
            "is_verified_purchase",
            "created_at",
            "updated_at",
        ]

    def get_username(self, obj):
        if obj.user:
            return obj.user.username
        return "Guest"

    def validate_rating(self, value):
        if value < 1 or value > 5:
            raise serializers.ValidationError(
                "Rating must be between 1 and 5."
            )
        return value

    def validate_comment(self, value):
        if not value.strip():
            raise serializers.ValidationError(
                "Please enter a review comment."
            )
        return value.strip()
