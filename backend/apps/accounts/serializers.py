"""Serializers for authentication, profile management, and settings."""

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

User = get_user_model()

WEIGHT_KEYS = ("completeness", "uniqueness", "validity", "consistency", "accuracy")


def validate_dq_weights_dict(weights: dict) -> dict:
    if not isinstance(weights, dict):
        raise serializers.ValidationError("Weights must be a JSON object.")
    missing = [k for k in WEIGHT_KEYS if k not in weights]
    if missing:
        raise serializers.ValidationError(f"Missing weight keys: {', '.join(missing)}")
    cleaned = {}
    total = 0.0
    for key in WEIGHT_KEYS:
        try:
            val = float(weights[key])
        except (TypeError, ValueError) as exc:
            raise serializers.ValidationError(f"Weight for '{key}' must be a number.") from exc
        if val < 0.0 or val > 1.0:
            raise serializers.ValidationError(f"Weight for '{key}' must be between 0.0 and 1.0.")
        cleaned[key] = round(val, 4)
        total += val
    if abs(total - 1.0) > 0.005:
        raise serializers.ValidationError(
            f"Weights must sum to 1.0 (currently sums to {total:.4f})."
        )
    return cleaned


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "organization",
            "job_title",
            "default_dq_weights",
            "anomaly_contamination",
            "drift_psi_threshold",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "role", "created_at", "updated_at"]

    def validate_default_dq_weights(self, value):
        return validate_dq_weights_dict(value)

    def validate_anomaly_contamination(self, value):
        if not (0.005 <= value <= 0.45):
            raise serializers.ValidationError("Contamination must be between 0.005 and 0.45.")
        return value

    def validate_drift_psi_threshold(self, value):
        if not (0.05 <= value <= 1.0):
            raise serializers.ValidationError("PSI threshold must be between 0.05 and 1.0.")
        return value


class AdminUserUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "email", "role", "is_active", "created_at"]
        read_only_fields = ["id", "username", "email", "created_at"]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    password_confirm = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = [
            "username",
            "email",
            "password",
            "password_confirm",
            "first_name",
            "last_name",
            "organization",
            "job_title",
        ]

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate(self, attrs):
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        return attrs

    def create(self, validated_data):
        validated_data.pop("password_confirm")
        password = validated_data.pop("password")
        # Public registration always assigns 'analyst' role (admins are promoted via admin/CLI)
        user = User.objects.create_user(password=password, role=User.Role.ANALYST, **validated_data)
        return user


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        identifier = attrs.get("username", "").strip()
        password = attrs.get("password", "")
        user = authenticate(username=identifier, password=password)
        if user is None and "@" in identifier:
            try:
                user_obj = User.objects.get(email__iexact=identifier)
                user = authenticate(username=user_obj.username, password=password)
            except User.DoesNotExist:
                user = None
        if user is None:
            raise serializers.ValidationError("Invalid username/email or password.")
        if not user.is_active:
            raise serializers.ValidationError("User account is disabled.")
        attrs["user"] = user
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)
    new_password_confirm = serializers.CharField(write_only=True, min_length=8)

    def validate_current_password(self, value):
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate_new_password(self, value):
        validate_password(value, user=self.context["request"].user)
        return value

    def validate(self, attrs):
        if attrs["new_password"] != attrs["new_password_confirm"]:
            raise serializers.ValidationError({"new_password_confirm": "New passwords do not match."})
        return attrs
