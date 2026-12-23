from app import create_app


def test_health():
    response = create_app({'TESTING': True, 'SECRET_KEY': 'test-only'}).test_client().get('/api/health')
    assert response.status_code == 200
    assert response.json == {'status': 'ok'}
