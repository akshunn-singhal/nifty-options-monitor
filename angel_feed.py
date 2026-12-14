
import pyotp
from SmartApi import SmartConnect

from config import (
    ANGEL_API_KEY,
    ANGEL_CLIENT_CODE,
    ANGEL_PIN,
    ANGEL_TOTP_SECRET,
    credentials_configured
)


def connect_angel():
    if not credentials_configured():
        raise RuntimeError(
            "Angel One credentials are missing from .env"
        )

    print("Connecting to Angel One SmartAPI...")

    try:
        totp = pyotp.TOTP(ANGEL_TOTP_SECRET).now()

        client = SmartConnect(api_key=ANGEL_API_KEY)

        response = client.generateSession(
            ANGEL_CLIENT_CODE,
            ANGEL_PIN,
            totp
        )

        if not response or not response.get("status"):
            message = (
                response.get("message", "Login failed")
                if response else "Empty API response"
            )
            raise RuntimeError(message)

        data = response.get("data") or {}
        refresh_token = data.get("refreshToken")

        if not refresh_token:
            raise RuntimeError("Refresh token missing")

        profile = client.getProfile(refresh_token)

        if not profile or not profile.get("status"):
            raise RuntimeError("Profile verification failed")

        print("ANGEL ONE LOGIN SUCCESSFUL")
        print("Client profile verified.")
        print("Session established successfully.")

        return client

    except Exception as error:
        print("ANGEL ONE CONNECTION FAILED")
        print("Error:", str(error))
        return None


if __name__ == "__main__":
    connection = connect_angel()

    if connection:
        print("Ready for market-data integration.")
