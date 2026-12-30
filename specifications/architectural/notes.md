# Why the architecture is as it is

- **Hazards.** A small model of the unit computed a product of 2 x 4 tiles with K = 64. With only
  read-after-write checked the product was wrong; with write-after-read as well it was right.
  Write-after-write never mattered, because one engine loads in order. It is kept to protect changes.
- **Bandwidth.** `capacity.csv` assumes K = 64, a 64-bit bus and every tile loaded anew for each
  block. Above 1 the bus limits the unit. Of these shapes only 2 x 4 keeps the array busy, and only
  with INT8 results.
- **Roofline.** Sum slots limit how often a loaded tile is used. A larger matrix does not change that
  by itself, so the curve may look nearly flat from 64 to 512. Vary block shape and bus width too.
- **Depth.** The proposal says a K above 64 forces buffer swapping. By capacity it depends on the block:
  see the third column of `capacity.csv`.
