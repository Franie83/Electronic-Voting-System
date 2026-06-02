import os
import sys

# Add the current directory to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import create_app, socketio

app = create_app()

if __name__ == '__main__':
    print("=" * 50)
    print("ICAN Electronic Voting System")
    print("=" * 50)
    print(f"Working directory: {os.getcwd()}")
    print(f"Template folder: {app.template_folder}")
    print("Server starting at: http://127.0.0.1:5000")
    print("Press Ctrl+C to stop the server")
    print("=" * 50)
    print("✅ Real-time voting updates enabled via Socket.IO")
    print("=" * 50)
    
    # Use socketio.run instead of app.run for real-time features
    socketio.run(app, host='127.0.0.1', port=5000, debug=True, allow_unsafe_werkzeug=True)