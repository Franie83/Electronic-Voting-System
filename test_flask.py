from flask import Flask, render_template
import os

# Get the absolute path
base_dir = os.path.dirname(os.path.abspath(__file__))
template_dir = os.path.join(base_dir, 'templates')

print(f"Current directory: {os.getcwd()}")
print(f"Base directory: {base_dir}")
print(f"Template directory: {template_dir}")
print(f"Template folder exists: {os.path.exists(template_dir)}")

if os.path.exists(template_dir):
    print("\nFiles in templates folder:")
    for file in os.listdir(template_dir):
        print(f"  - {file}")

app = Flask(__name__, template_folder=template_dir)

@app.route('/')
def home():
    return render_template('index.html')

@app.route('/test')
def test():
    return "Test page works!"

if __name__ == '__main__':
    print("\nStarting server...")
    app.run(debug=True, port=5000)