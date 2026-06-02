{% extends "base.html" %}

{% block content %}
<div class="row justify-content-center">
    <div class="col-md-5">
        <div class="card shadow">
            <div class="card-header bg-primary text-white text-center">
                <h3 class="mb-0">Verify Your Email</h3>
            </div>
            <div class="card-body text-center">
                <div class="mb-4">
                    <i class="bi bi-envelope-paper" style="font-size: 64px; color: #007bff;"></i>
                </div>
                <p class="lead">Please enter the 6-digit code sent to</p>
                <p><strong>{{ email }}</strong></p>
                
                <form method="POST">
                    <div class="mb-3">
                        <input type="text" class="form-control form-control-lg text-center" 
                               id="otp" name="otp" placeholder="000000" 
                               maxlength="6" required autofocus
                               style="font-size: 32px; letter-spacing: 5px;">
                    </div>
                    <button type="submit" class="btn btn-primary btn-lg w-100">Verify & Login</button>
                </form>
                
                <hr>
                
                <div class="mt-3">
                    <p>Didn't receive the code?</p>
                    <a href="{{ url_for('auth.resend_otp') }}" class="btn btn-outline-secondary">Resend Code</a>
                </div>
                
                <div class="mt-3">
                    <small class="text-muted">
                        <i class="bi bi-info-circle"></i> 
                        The code expires in 5 minutes for security.
                    </small>
                </div>
            </div>
        </div>
    </div>
</div>

<script>
// Auto-submit when OTP reaches 6 digits
document.getElementById('otp').addEventListener('input', function(e) {
    if (e.target.value.length === 6) {
        e.target.form.submit();
    }
});
</script>
{% endblock %}