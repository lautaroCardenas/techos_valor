// Agrega un campo de búsqueda arriba de los desplegables largos (obras, clientes).
// Se activa con el atributo data-buscador="Texto de ayuda" en el <select>.
//
// Las opciones que no coinciden se sacan de la lista (ocultarlas con `hidden` no
// funciona en todos los celulares) y vuelven cuando se borra la búsqueda.

function normalizar(texto) {
  return texto.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

document.querySelectorAll("select[data-buscador]").forEach((select) => {
  const opciones = Array.from(select.options).map((opcion) => ({
    opcion,
    texto: normalizar(opcion.textContent),
  }));

  const buscador = document.createElement("input");
  buscador.type = "search";
  buscador.className = "buscador-select";
  buscador.placeholder = select.dataset.buscador;
  buscador.setAttribute("aria-label", select.dataset.buscador);
  buscador.autocomplete = "off";
  select.before(buscador);

  buscador.addEventListener("input", () => {
    const palabras = normalizar(buscador.value).split(/\s+/).filter(Boolean);
    const elegida = select.value;

    const visibles = opciones.filter(
      ({ opcion, texto }) =>
        opcion.value === "" ||
        opcion.value === elegida ||
        palabras.every((palabra) => texto.includes(palabra)),
    );
    select.replaceChildren(...visibles.map(({ opcion }) => opcion));

    // Si hay una sola coincidencia, se elige sola.
    const coincidencias = visibles.filter(({ opcion }) => opcion.value !== "" && opcion.value !== elegida);
    if (palabras.length && coincidencias.length === 1 && !elegida) {
      select.value = coincidencias[0].opcion.value;
      select.dispatchEvent(new Event("change", { bubbles: true }));
    }
  });

  // Enter en el buscador no envía el formulario.
  buscador.addEventListener("keydown", (event) => {
    if (event.key === "Enter") {
      event.preventDefault();
      select.focus();
    }
  });
});
