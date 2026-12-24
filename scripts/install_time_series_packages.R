# The exact urca release is checked again by the analysis.
if (!requireNamespace("urca",quietly=TRUE) ||
    as.character(utils::packageVersion("urca")) != "1.3.4") {
  # Use configured CRAN mirror (RSPM in Actions), falling back to CRAN.
  repos <- getOption("repos")
  if (is.null(repos) || length(repos)==0 || any(repos=="@CRAN@"))
    repos <- c(CRAN="https://cloud.r-project.org")
  install.packages("urca",repos=repos)
}
stopifnot(requireNamespace("urca",quietly=TRUE),
          as.character(utils::packageVersion("urca"))=="1.3.4")
