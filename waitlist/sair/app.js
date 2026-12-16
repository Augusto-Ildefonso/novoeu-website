// Leaving the waitlist: the link of every message carries a random token (?t=...) that proves the address is the person's.
(function () {
  var cfg = window.WAITLIST_CONFIG;
  var token = new URLSearchParams(window.location.search).get("t") || "";
  var button = document.getElementById("leave");
  var message = document.getElementById("message");
  var text = document.getElementById("text");
  var confirmBox = document.getElementById("confirm");
  var success = document.getElementById("success");
  var UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

  function show(textValue) {
    message.textContent = textValue;
  }

  if (!UUID.test(token)) {
    // No valid link: nothing can be removed from here.
    text.textContent = "Este link não está completo. Use o link de cancelamento da mensagem que você recebeu, ou escreva para support@novoeu.app.br.";
    button.hidden = true;
    return;
  }
  if (!cfg || !cfg.unsubscribeEndpoint) {
    show("Não foi possível sair agora. Escreva para support@novoeu.app.br.");
    button.hidden = true;
    return;
  }

  button.addEventListener("click", function () {
    show("");
    button.disabled = true;
    fetch(cfg.unsubscribeEndpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ token: token }),
    })
      .then(function (res) {
        if (!res.ok) throw new Error("bad_status");
        confirmBox.hidden = true;
        success.hidden = false;
      })
      .catch(function () {
        show("Não foi possível sair agora. Tente de novo em instantes ou escreva para support@novoeu.app.br.");
        button.disabled = false;
      });
  });
})();
