
const fileInput = document.getElementById("fileInput");
const fileName = document.getElementById("fileName");

if (fileInput && fileName) {

    fileInput.addEventListener("change", function () {

        if (this.files.length > 0) {
            fileName.textContent =
                "Selected file: " + this.files[0].name;
        } else {
            fileName.textContent =
                "Choose a file from your computer";
        }

    });

}
