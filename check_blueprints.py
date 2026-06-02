from app import create_app

app = create_app()
print("\n" + "="*50)
print("REGISTERED BLUEPRINTS:")
print("="*50)
for blueprint in app.blueprints:
    print(f"  - {blueprint}")
print("="*50)