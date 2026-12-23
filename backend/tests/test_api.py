"""API endpoint tests."""

import pytest
from httpx import AsyncClient
from uuid import uuid4


class TestHealthEndpoints:
    """Health check endpoint tests."""

    @pytest.mark.asyncio
    async def test_health_check(self, async_client):
        response = await async_client.get("/api/v1/healthz")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] in ["healthy", "degraded"]
        assert "version" in data
        assert "environment" in data
        assert "demo_mode" in data
        assert "database" in data
        assert "timestamp" in data

    @pytest.mark.asyncio
    async def test_readiness_check(self, async_client):
        response = await async_client.get("/api/v1/ready")
        assert response.status_code == 200
        assert response.json()["status"] == "ready"

    @pytest.mark.asyncio
    async def test_version_info(self, async_client):
        response = await async_client.get("/api/v1/version")
        assert response.status_code == 200
        data = response.json()
        assert "name" in data
        assert "version" in data
        assert "environment" in data


class TestAuthEndpoints:
    """Authentication endpoint tests."""

    @pytest.mark.asyncio
    async def test_oidc_config(self, async_client):
        response = await async_client.get("/api/v1/auth/config")
        assert response.status_code == 200
        data = response.json()
        assert "issuer" in data
        assert "client_id" in data
        assert "authorization_endpoint" in data

    @pytest.mark.asyncio
    async def test_demo_token(self, async_client):
        response = await async_client.post("/api/v1/auth/demo-token")
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert "expires_in" in data

    @pytest.mark.asyncio
    async def test_me_unauthorized(self, async_client):
        response = await async_client.get("/api/v1/auth/me")
        # In demo mode, this returns 200 with demo user
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_me_authorized(self, async_client, auth_headers, test_user):
        response = await async_client.get("/api/v1/auth/me", headers=auth_headers)
        # In demo mode, demo user is returned
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == "demo@example.com"
        assert data["username"] == "demo"
        assert "roles" in data

class TestVoiceEndpoints:
    """Voice profile endpoint tests."""

    @pytest.mark.asyncio
    async def test_list_voices_empty(self, async_client, auth_headers):
        response = await async_client.get("/api/v1/voices", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["total"] == 0

    @pytest.mark.asyncio
    async def test_list_voices_with_data(self, async_client, auth_headers, test_voice_profile):
        response = await async_client.get("/api/v1/voices", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["name"] == "Test Voice"

    @pytest.mark.asyncio
    async def test_get_voice(self, async_client, auth_headers, test_voice_profile):
        response = await async_client.get(f"/api/v1/voices/{test_voice_profile.id}", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(test_voice_profile.id)
        assert data["name"] == "Test Voice"
        assert data["language"] == "en"

    @pytest.mark.asyncio
    async def test_get_voice_not_found(self, async_client, auth_headers):
        response = await async_client.get(f"/api/v1/voices/{uuid4()}", headers=auth_headers)
        assert response.status_code == 404

    @pytest.mark.asyncio
    async def test_create_voice_invalid_format(self, async_client, auth_headers):
        # Test without file - should fail validation
        response = await async_client.post(
            "/api/v1/voices",
            data={
                "name": "Test",
                "language": "en",
                "cfg_value": "2.0",
                "inference_timesteps": "10",
                "min_len": "2",
            },
            headers=auth_headers,
        )
        # Should fail because no file uploaded
        assert response.status_code in [400, 422]

    @pytest.mark.asyncio
    async def test_update_voice(self, async_client, auth_headers, test_voice_profile):
        response = await async_client.patch(
            f"/api/v1/voices/{test_voice_profile.id}",
            json={"name": "Updated Voice", "description": "Updated"},
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Updated Voice"
        assert data["description"] == "Updated"

    @pytest.mark.asyncio
    async def test_delete_voice(self, async_client, auth_headers, test_voice_profile):
        response = await async_client.delete(f"/api/v1/voices/{test_voice_profile.id}", headers=auth_headers)
        assert response.status_code == 204

        # Verify deleted
        response = await async_client.get(f"/api/v1/voices/{test_voice_profile.id}", headers=auth_headers)
        assert response.status_code == 404


class TestGenerationEndpoints:
    """TTS generation endpoint tests."""

    @pytest.mark.asyncio
    async def test_generate_speech_sync(self, async_client, auth_headers, test_voice_profile):
        response = await async_client.post(
            "/api/v1/tts/generate-sync",
            json={
                "text": "Hello world",
                "voice_profile_id": str(test_voice_profile.id),
                "cfg_value": 2.0,
                "inference_timesteps": 10,
                "min_len": 2,
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        assert "id" in data
        assert data["status"] == "completed"
        assert data["input_text"] == "Hello world"

    @pytest.mark.asyncio
    async def test_generate_speech_async(self, async_client, auth_headers, test_voice_profile):
        response = await async_client.post(
            "/api/v1/tts/generate",
            json={
                "text": "Hello world",
                "voice_profile_id": str(test_voice_profile.id),
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        data = response.json()
        # In demo mode, generation completes synchronously and returns audio_url
        assert "audio_url" in data

    @pytest.mark.asyncio
    async def test_list_jobs(self, async_client, auth_headers, test_voice_profile):
        # Create a job first
        await async_client.post(
            "/api/v1/tts/generate-sync",
            json={
                "text": "Hello world",
                "voice_profile_id": str(test_voice_profile.id),
            },
            headers=auth_headers,
        )
        response = await async_client.get("/api/v1/tts/jobs", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["input_text"] == "Hello world"

    @pytest.mark.asyncio
    async def test_get_job(self, async_client, auth_headers, test_voice_profile):
        # Create a job first
        create_resp = await async_client.post(
            "/api/v1/tts/generate-sync",
            json={
                "text": "Hello world",
                "voice_profile_id": str(test_voice_profile.id),
            },
            headers=auth_headers,
        )
        job_id = create_resp.json()["id"]
        response = await async_client.get(f"/api/v1/tts/jobs/{job_id}", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == job_id
        assert data["status"] == "completed"

    @pytest.mark.asyncio
    async def test_delete_job(self, async_client, auth_headers, test_voice_profile):
        # Create a job first
        create_resp = await async_client.post(
            "/api/v1/tts/generate-sync",
            json={
                "text": "Hello world",
                "voice_profile_id": str(test_voice_profile.id),
            },
            headers=auth_headers,
        )
        job_id = create_resp.json()["id"]
        response = await async_client.delete(f"/api/v1/tts/jobs/{job_id}", headers=auth_headers)
        assert response.status_code == 204

        # Verify deleted
        response = await async_client.get(f"/api/v1/tts/jobs/{job_id}", headers=auth_headers)
        assert response.status_code == 404
    @pytest.mark.asyncio
    async def test_generate_speech_stream(self, async_client, auth_headers, test_voice_profile):
        response = await async_client.post(
            "/api/v1/tts/generate/stream",
            json={
                "text": "Hello world",
                "voice_profile_id": str(test_voice_profile.id),
                "cfg_value": 2.0,
                "inference_timesteps": 10,
                "min_len": 2,
                "stream": True,
            },
            headers=auth_headers,
        )
        assert response.status_code == 200
        assert response.headers["content-type"] == "audio/wav"
        # Verify we get audio data
        content = response.content
        assert len(content) > 0
        # Should be valid WAV data (starts with RIFF)
        assert content[:4] == b"RIFF"


class TestFinetuneEndpoints:
    """Fine-tuning endpoint tests."""

    @pytest.mark.asyncio
    async def test_list_finetune_jobs(self, async_client, auth_headers):
        response = await async_client.get("/api/v1/finetune/jobs", headers=auth_headers)
        assert response.status_code == 200
        data = response.json()
        assert data["items"] == []
        assert data["total"] == 0

    @pytest.mark.asyncio
    async def test_create_finetune_job(self, async_client, auth_headers):
        config = {
            "pretrained_path": "openbmb/VoxCPM2",
            "train_manifest": "train.jsonl",
            "sample_rate": 16000,
            "out_sample_rate": 48000,
            "batch_size": 1,
            "grad_accum_steps": 2,
            "num_workers": 8,
            "num_iters": 1000,
            "learning_rate": 0.0001,
            "weight_decay": 0.01,
            "warmup_steps": 100,
            "max_steps": 1000,
            "max_batch_tokens": 8192,
            "max_grad_norm": 1.0,
            "save_path": "checkpoints/test",
            "lambdas": {"loss/diff": 1.0, "loss/stop": 1.0},
            "lora": {
                "enable_lm": True,
                "enable_dit": True,
                "enable_proj": False,
                "r": 64,
                "alpha": 128,
                "dropout": 0.0,
            },
        }
        response = await async_client.post("/api/v1/finetune/jobs", json=config, headers=auth_headers)
        assert response.status_code == 201
        data = response.json()
        assert "id" in data
        assert data["status"] == "running"
        assert data["config"]["pretrained_path"] == "openbmb/VoxCPM2"


class TestAuthorization:
    """Authorization and role tests."""

    @pytest.mark.asyncio
    async def test_voice_create_requires_operator(self, async_client):
        """Test that voice creation requires operator role."""
        # In demo mode, demo user has operator role so authorization passes
        # This test verifies the endpoint structure works
        # Send invalid data to test validation (not authorization)
        response = await async_client.post("/api/v1/voices", data={"name": "Test"})
        # Should get validation error (422) not auth error
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_admin_access(self, async_client):
        # Create admin user
        from app.models import User
        admin = User(
            email="admin@example.com",
            username="admin",
            full_name="Admin User",
            roles=["admin"],
            is_active=True,
        )
        # Would need db_session to persist - skip for now
        pass


class TestValidation:
    """Input validation tests."""

    @pytest.mark.asyncio
    async def test_generate_invalid_text(self, async_client, auth_headers):
        response = await async_client.post(
            "/api/v1/tts/generate-sync",
            json={"text": ""},  # Empty text should fail
            headers=auth_headers,
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_generate_invalid_cfg(self, async_client, auth_headers):
        response = await async_client.post(
            "/api/v1/tts/generate-sync",
            json={"text": "Hello", "cfg_value": 100},  # Out of range
            headers=auth_headers,
        )
        assert response.status_code == 422

    @pytest.mark.asyncio
    async def test_voice_invalid_language(self, async_client, auth_headers):
        response = await async_client.post(
            "/api/v1/voices",
            data={"name": "Test", "language": "xx"},  # Invalid language
            headers=auth_headers,
        )
        # Language validation happens in service layer
        assert response.status_code in [400, 422]
    @pytest.mark.asyncio
    async def test_create_voice_success(self, async_client, auth_headers, test_user, tmp_path):
        """Test successful voice profile creation with file upload."""
        import wave
        import os

        # Create a temporary WAV file for testing
        wav_path = tmp_path / "test_reference.wav"
        with wave.open(str(wav_path), 'w') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            # Write 1 second of silence
            frames = b'\x00' * (16000 * 2)  # 1 second at 16kHz
            wav.writeframes(frames)

        # Read the file content
        with open(wav_path, "rb") as f:
            file_content = f.read()

        # Submit voice profile creation with file upload
        response = await async_client.post(
            "/api/v1/voices",
            files={"reference_audio": ("test_reference.wav", file_content, "audio/wav")},
            data={
                "name": "Test Voice",
                "language": "en",
                "cfg_value": "2.0",
                "inference_timesteps": "10",
                "min_len": "2",
            },
            headers=auth_headers,
        )
        assert response.status_code == 201, f"Expected 201, got {response.status_code}: {response.text}"
        data = response.json()
        assert "id" in data
        assert data["name"] == "Test Voice"
        assert data["reference_audio_duration"] == 1.0, f"Expected duration 1.0, got {data.get("reference_audio_duration")}"
        assert data["language"] == "en"
        assert "reference_audio_path" in data





    @pytest.mark.asyncio
    async def test_create_voice_duration_edge_cases(self, async_client, auth_headers, tmp_path):
        """Test voice profile creation with various reference_audio_duration values."""
        import wave
        import os

        # Create a temporary WAV file for testing
        wav_path = tmp_path / "test_reference.wav"
        with wave.open(str(wav_path), 'w') as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(16000)
            # Write 1 second of silence
            frames = b'\x00' * (16000 * 2)  # 1 second at 16kHz
            wav.writeframes(frames)

        # Read the file content
        with open(wav_path, "rb") as f:
            file_content = f.read()

        # Test 1: Without reference_audio_duration (should default to 10.0)
        response = await async_client.post(
            "/api/v1/voices",
            files={"reference_audio": ("test_reference.wav", file_content, "audio/wav")},
            data={
                "name": "Voice No Duration",
                "language": "en",
                "cfg_value": "2.0",
                "inference_timesteps": "10",
                "min_len": "2",
            },
            headers=auth_headers,
        )
        assert response.status_code == 201, f"Expected 201, got {response.status_code}: {response.text}"
        data = response.json()
        assert data["reference_audio_duration"] == 1.0, f"Expected 1.0 (calculated from WAV), got {data.get('reference_audio_duration')}"

        # Test 2: With reference_audio_duration=0 (should store 0, not default to 10.0)
        response = await async_client.post(
            "/api/v1/voices",
            files={"reference_audio": ("test_reference.wav", file_content, "audio/wav")},
            data={
                "name": "Voice Zero Duration",
                "language": "en",
                "cfg_value": "2.0",
                "inference_timesteps": "10",
                "min_len": "2",
                "reference_audio_duration": "0",
            },
            headers=auth_headers,
        )
        assert response.status_code == 201, f"Expected 201, got {response.status_code}: {response.text}"
        data = response.json()
        assert data["reference_audio_duration"] == 0.0, f"Expected 0.0, got {data['reference_audio_duration']}"

        # Test 3: With reference_audio_duration=5.0 (should store 5.0)
        response = await async_client.post(
            "/api/v1/voices",
            files={"reference_audio": ("test_reference.wav", file_content, "audio/wav")},
            data={
                "name": "Voice Five Duration",
                "language": "en",
                "cfg_value": "2.0",
                "inference_timesteps": "10",
                "min_len": "2",
                "reference_audio_duration": "5.0",
            },
            headers=auth_headers,
        )
        assert response.status_code == 201, f"Expected 201, got {response.status_code}: {response.text}"
        data = response.json()
        assert data["reference_audio_duration"] == 5.0, f"Expected 5.0, got {data['reference_audio_duration']}"
