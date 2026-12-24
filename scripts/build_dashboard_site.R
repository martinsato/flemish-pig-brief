args <- commandArgs(trailingOnly=TRUE)
stopifnot(length(args)==2)
app_dir <- args[1]; dest <- args[2]
source(file.path(app_dir,"R/dashboard_data.R"))
source(file.path(app_dir,"R/dashboard_intelligence.R"))
source(file.path(app_dir,"R/dashboard_weather.R"))
d <- load_market_dashboard(app_dir)
stopifnot(!is.null(d$diagnostics),length(d$reports)==2L)
w <- active_weather(load_dashboard_weather(app_dir))
if(is.null(w$rows)) stop(w$message)
# The output includes WebAssembly package dependencies and does not need a Shiny server.
shinylive::export(app_dir,dest,wasm_packages=TRUE,
                  template_params=list(title="Flemish Pig Market Intelligence"))
stopifnot(file.exists(file.path(dest,"index.html")))
