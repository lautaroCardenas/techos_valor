// Ventana con el detalle de un presupuesto (listado de presupuestos y detalle de obra).
//
// Los eventos se escuchan en el documento y no en cada botón: así también funcionan
// en los detalles que se traen del servidor recién cuando se abren.

const cargando = new Set();

async function abrirModal(modalId, detalleUrl) {
  let modal = document.getElementById(modalId);

  // En el listado de presupuestos el detalle no viene en la página: se pide la
  // primera vez que se abre y queda guardado para las siguientes.
  if (!modal && detalleUrl) {
    if (cargando.has(modalId)) return;
    cargando.add(modalId);
    try {
      const response = await fetch(detalleUrl, {
        headers: { "X-Requested-With": "XMLHttpRequest" },
      });
      if (!response.ok) throw new Error("No se pudo cargar el presupuesto");

      const plantilla = document.createElement("template");
      plantilla.innerHTML = (await response.text()).trim();
      const nuevo = plantilla.content.querySelector(`#${modalId}`);
      if (!nuevo) throw new Error("No se pudo cargar el presupuesto");

      document.body.appendChild(nuevo);
      modal = nuevo;
    } catch (error) {
      alert("No se pudo abrir el presupuesto. Revisá la conexión e intentá de nuevo.");
      return;
    } finally {
      cargando.delete(modalId);
    }
  }

  if (modal) modal.hidden = false;
}

function cerrarModales() {
  document.querySelectorAll(".presupuesto__modal").forEach((modal) => {
    modal.hidden = true;
  });
}

document.addEventListener("click", (event) => {
  // Abrir: los botones "Presupuesto N" y la tarjeta de la obra.
  const boton = event.target.closest(
    ".presupuesto__btn[data-modal], .obradetalle__presupuesto__btn[data-modal]",
  );
  if (boton) {
    abrirModal(boton.dataset.modal, boton.dataset.detalleUrl);
    return;
  }

  const tarjeta = event.target.closest(".presupuestos__mostrar__link[data-modal]");
  if (tarjeta && !event.target.closest("button, a")) {
    abrirModal(tarjeta.dataset.modal, tarjeta.dataset.detalleUrl);
    return;
  }

  // Cerrar: con la cruz o tocando fuera de la ventana.
  if (event.target.closest(".presupuesto__modal__cerrar")) {
    const modal = event.target.closest(".presupuesto__modal");
    if (modal) modal.hidden = true;
    return;
  }

  if (event.target.classList.contains("presupuesto__modal")) {
    event.target.hidden = true;
  }
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    cerrarModales();
    return;
  }

  const tarjeta = event.target.closest?.(".presupuestos__mostrar__link[data-modal]");
  if (tarjeta && (event.key === "Enter" || event.key === " ")) {
    event.preventDefault();
    abrirModal(tarjeta.dataset.modal, tarjeta.dataset.detalleUrl);
  }
});

// Editar: muestra el formulario dentro de la misma ventana.
document.addEventListener("click", async (event) => {
  const boton = event.target.closest("[data-editar-presupuesto]");
  if (!boton) return;

  const modal = boton.closest(".presupuesto__modal");
  const detalle = modal.querySelector(".presupuesto__detalle");
  const edicion = modal.querySelector(".presupuesto__edicion");

  detalle.hidden = true;
  edicion.hidden = false;

  // Si ya se cargó, no volver a solicitarlo.
  if (edicion.dataset.cargado === "true") return;

  try {
    const response = await fetch(edicion.dataset.formUrl);

    if (!response.ok) {
      throw new Error("No se pudo cargar el formulario");
    }

    edicion.innerHTML = await response.text();
    edicion.dataset.cargado = "true";
  } catch (error) {
    edicion.innerHTML = `
      <p>No se pudo cargar el formulario.</p>
      <button type="button" class="presupuesto__cancelar__editar">
        Volver
      </button>
    `;
  }
});

document.addEventListener("submit", async (event) => {
  const form = event.target.closest(".presupuesto__form__editar");

  if (!form) return;

  event.preventDefault();

  const modal = form.closest(".presupuesto__modal");
  const detalle = modal.querySelector(".presupuesto__detalle");
  const edicion = modal.querySelector(".presupuesto__edicion");

  const botonGuardar = form.querySelector('button[type="submit"]');

  botonGuardar.disabled = true;
  botonGuardar.textContent = "Guardando...";

  try {
    const response = await fetch(form.action, {
      method: "POST",
      body: new FormData(form),
      headers: {
        "X-Requested-With": "XMLHttpRequest",
      },
    });

    const html = await response.text();

    if (!response.ok) {
      edicion.innerHTML = html;
      return;
    }

    detalle.innerHTML = html;
    edicion.hidden = true;
    detalle.hidden = false;

    edicion.innerHTML = "";
    edicion.dataset.cargado = "false";
  } catch (error) {
    alert("Ocurrió un error al guardar el presupuesto.");
  } finally {
    botonGuardar.disabled = false;
  }
});

document.addEventListener("click", (event) => {
  const boton = event.target.closest(".presupuesto__cancelar__editar");

  if (!boton) return;

  const modal = boton.closest(".presupuesto__modal");

  const detalle = modal.querySelector(".presupuesto__detalle");

  const edicion = modal.querySelector(".presupuesto__edicion");

  edicion.hidden = true;
  detalle.hidden = false;
});
