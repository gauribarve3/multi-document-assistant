from app.services.duplicate import calculate_hash

def test_hash_calculation():
    text1 = "Hello, world!"
    text2 = "Hello, world!"
    text3 = "Different content"
    
    hash1 = calculate_hash(text1)
    hash2 = calculate_hash(text2)
    hash3 = calculate_hash(text3)
    
    assert hash1 == hash2
    assert hash1 != hash3
