document.addEventListener("DOMContentLoaded",()=>{
  document.querySelectorAll("[data-v9-nav]").forEach(button=>{
    button.addEventListener("click",()=>{
      const destination=document.querySelector('#nav [data-page="'+button.dataset.v9Nav+'"]');
      if(destination){destination.click();document.getElementById("content")?.scrollIntoView({block:"start",behavior:window.matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth"});}
    });
  });
});
