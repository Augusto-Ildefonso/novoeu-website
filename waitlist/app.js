(function () {
  var cfg = window.WAITLIST_CONFIG;
  var form = document.getElementById("form");
  var message = document.getElementById("message");
  var button = document.getElementById("submit");
  var success = document.getElementById("success");
  var emailInput = form.elements.email;
  var EMAIL_RE = /^[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}$/i;

  function show(text, kind) {
    message.textContent = text;
    message.dataset.kind = kind || "error";
  }

  function done() {
    form.hidden = true;
    success.hidden = false;
    success.scrollIntoView({ behavior: "smooth", block: "center" });
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    show("");
    emailInput.removeAttribute("aria-invalid");

    // Bots fill the hidden field; pretend it worked.
    if (form.elements.website.value) return done();

    var email = emailInput.value.trim();
    var name = form.elements.name.value.trim();
    if (!EMAIL_RE.test(email) || email.length > 254) {
      emailInput.setAttribute("aria-invalid", "true");
      show("Digite um e-mail válido.");
      emailInput.focus();
      return;
    }
    if (!cfg || !cfg.endpoint) {
      show("A lista ainda não está configurada.");
      return;
    }

    button.disabled = true;
    fetch(cfg.endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email: email, name: name || null }),
    })
      .then(function (res) {
        // The function treats an e-mail already on the list as success too.
        if (res.ok) return done();
        show("Não foi possível entrar na lista agora. Tente de novo em instantes.");
      })
      .catch(function () {
        show("Sem conexão. Verifique a internet e tente de novo.");
      })
      .finally(function () {
        button.disabled = false;
      });
  });
})();
