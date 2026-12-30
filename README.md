# icy-pingus-emporium
personal custom website that i can easily help people search up my tcgplayer inventory. unfortunately, i can't take the TCGPlayer API to work with that to automatically update, but it can at least make searching a lot easier hopefully. also using claude to test it out and to see how helpful it is to use as a personal project :D


A public page for browsing the shop's trading cards. The site is everything in `site/`.

**Update stock:** open `update.html` on the live site and follow its four steps.

**Refresh:** the "Update the shop" action runs after each stock upload. To refresh prices without new stock, run it from the Actions tab. It gets prices and card pictures from [TCG Tracking](https://openapi.tcgtracking.com), then puts the site online. If an upload is damaged, the action stops and the live shop stays as it was.

**First-time setup:** in the repository's Settings, open Pages and set Source to "GitHub Actions". Then run "Update the shop" from the Actions tab.

This site is independent and is not run or endorsed by TCGplayer.
