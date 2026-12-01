const foodItemDialog = document.querySelector("#food-item-dialog");

if (foodItemDialog instanceof HTMLDialogElement) {
  const openButton = document.querySelector("[data-food-item-dialog-open]");
  const closeButton = foodItemDialog.querySelector(
    "[data-food-item-dialog-close]",
  );

  openButton?.addEventListener("click", () => foodItemDialog.showModal());
  closeButton?.addEventListener("click", () => foodItemDialog.close());
  foodItemDialog.addEventListener("click", (event) => {
    if (event.target === foodItemDialog) foodItemDialog.close();
  });

  if (foodItemDialog.hasAttribute("data-open-on-load")) {
    foodItemDialog.showModal();
  }
}
