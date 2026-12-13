const reviewDialog = document.querySelector("#review-dialog");

if (reviewDialog instanceof HTMLDialogElement) {
  const openButton = document.querySelector("[data-review-dialog-open]");
  const closeButton = reviewDialog.querySelector("[data-review-dialog-close]");

  openButton?.addEventListener("click", () => reviewDialog.showModal());
  closeButton?.addEventListener("click", () => reviewDialog.close());
  reviewDialog.addEventListener("click", (event) => {
    if (event.target === reviewDialog) reviewDialog.close();
  });

  const photoInputs = [
    ...reviewDialog.querySelectorAll(".review-image-upload input[type='file']"),
  ];
  const photoName = reviewDialog.querySelector("[data-review-photo-name]");
  const emptyPhotoName = photoName?.textContent ?? "";
  photoInputs.forEach((input) => {
    input.addEventListener("change", () => {
      if (input.files.length) {
        photoInputs.forEach((otherInput) => {
          if (otherInput !== input) otherInput.value = "";
        });
      }
      if (photoName) {
        const selectedInput = photoInputs.find((item) => item.files.length);
        photoName.textContent = selectedInput?.files[0].name ?? emptyPhotoName;
      }
    });
  });

  if (reviewDialog.hasAttribute("data-open-on-load")) reviewDialog.showModal();
}
