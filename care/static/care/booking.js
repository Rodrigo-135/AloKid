// El QR se decodifica localmente. Solo el código viaja en el POST protegido por CSRF.
(() => {
  const form = document.getElementById("qr-form");
  if (!form || !window.jsQR || !window.createImageBitmap) return;
  const input = document.getElementById("qr-file");
  const result = document.getElementById("qr-result");
  form.hidden = false;
  input.addEventListener("change", async () => {
    const file = input.files[0];
    if (!file) return;
    input.disabled = true;
    result.textContent = "Leyendo QR…";
    let photo;
    try {
      if (file.size > 12 * 1024 * 1024) throw new Error();
      photo = await createImageBitmap(file);
      const scale = Math.min(1, 1600 / Math.max(photo.width, photo.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(photo.width * scale);
      canvas.height = Math.round(photo.height * scale);
      const context = canvas.getContext("2d");
      context.drawImage(photo, 0, 0, canvas.width, canvas.height);
      const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
      const qr = jsQR(pixels.data, pixels.width, pixels.height);
      if (!qr?.data) throw new Error();
      form.elements.code.value = qr.data;
      result.textContent = "Validando QR…";
      form.requestSubmit();
    } catch {
      input.disabled = false;
      input.value = "";
      result.textContent = "No pudimos leer el QR. Prueba con otra imagen de hasta 12 MB o usa el PIN.";
    } finally {
      photo?.close();
    }
  });
})();
