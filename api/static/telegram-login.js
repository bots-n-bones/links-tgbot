(() => {
  const button = document.getElementById("telegram-login-button");
  if (!button) return;
  const status = document.getElementById("telegram-login-status");
  const config = JSON.parse(document.getElementById("telegram-login-config").textContent);
  const showError = (message) => {
    status.textContent = message;
    button.disabled = false;
  };

  if (!window.Telegram?.Login) {
    showError("Telegram could not load. Reload the page to try again.");
    button.disabled = true;
    return;
  }

  Telegram.Login.init({client_id: Number(config.client_id), scope: ["profile"], nonce: config.nonce});
  button.disabled = false;
  button.addEventListener("click", () => {
    status.textContent = "";
    button.disabled = true;
    try {
      Telegram.Login.open(async (result) => {
        if (!result?.id_token && !result?.legacy_auth) {
          showError(result?.error === "auth_result_unavailable"
            ? "Telegram confirmation could not be received. Please retry in your regular browser."
            : "Login was cancelled or declined. Please try again.");
          return;
        }
        try {
          const response = await fetch("/login/callback", {
            method: "POST",
            credentials: "same-origin",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(result.id_token
              ? {id_token: result.id_token}
              : {legacy_auth: result.legacy_auth, login_nonce: config.nonce}),
          });
          const data = await response.json();
          if (!response.ok) {
            showError(data.error || "Login failed. Reload the page and try again.");
            return;
          }
          window.location.assign("/");
        } catch {
          showError("Connection failed. Reload the page and try again.");
        }
      });
    } catch {
      showError("Telegram could not open. Allow popups and try again.");
    }
  });
})();
