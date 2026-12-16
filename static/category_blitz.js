// category_blitz.js - Implements interactive 沙盘 UI
function loadCategoryIntel() {
    const grid = document.getElementById("tile-grid");
    if (!grid) return;
    grid.textContent = "";
    // Create 32x20 matrix
    for(let i=0; i<640; i++) {
        const tile = document.createElement("div");
        tile.className = "c-tile";
        tile.addEventListener("click", () => alert("Ad ID: " + i));
        grid.appendChild(tile);
    }
}
window.loadCategoryIntel = loadCategoryIntel;
