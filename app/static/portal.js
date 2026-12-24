"use strict";
function protectLogo(img){if(!img.matches("img[data-logo]"))return;if(img.complete&&!img.naturalWidth)img.hidden=true;img.addEventListener("error",()=>{img.hidden=true},{once:true})}
document.querySelectorAll("img[data-logo]").forEach(protectLogo);
