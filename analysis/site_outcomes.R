# Is it the local labour market, or the site?
# Employment Service results by service delivery site, Ontario, 2022-23.
#
# Base R only, so there is nothing to install. From the repository root:
#
#   Rscript analysis/site_outcomes.R
#
# Reads   analysis/data/site_performance.csv   the gold site table, exported by the pipeline code
# Writes  analysis/output/results.csv          every figure quoted in the report
#         analysis/output/regions.csv          the regional table
#         analysis/output/funnel.png, regions.png
#         docs/site-analysis.md                the report
#
# The report is generated, not typed. Each conclusion in it is guarded by a
# stopifnot() below, so if new data ever stops supporting a sentence the script
# fails instead of printing it.

args <- commandArgs(trailingOnly = TRUE)
root <- if (length(args) > 0) args[1] else "."
at <- function(...) file.path(root, ...)

# ---------------------------------------------------------------- data

sites <- read.csv(at("analysis", "data", "site_performance.csv"), stringsAsFactors = FALSE)
total_sites <- nrow(sites)
without_clients <- sum(is.na(sites$assisted_clients))
without_employed <- sum(!is.na(sites$assisted_clients) & is.na(sites$employed_at_exit))

# A rate needs both counts. A suppressed or unpublished count stays out; it is never estimated.
d <- sites[!is.na(sites$assisted_clients) & !is.na(sites$employed_at_exit), ]
d$not_employed <- d$assisted_clients - d$employed_at_exit
d$rate <- d$employed_at_exit / d$assisted_clients
n_sites <- nrow(d)
clients <- sum(d$assisted_clients)
employed <- sum(d$employed_at_exit)
overall <- employed / clients
outcome <- cbind(d$employed_at_exit, d$not_employed)
without_social_assistance_share <- sum(is.na(d$social_assistance_share))

# ---------------------------------------------------------------- 1. do sites differ more than chance?

# If every site had the same underlying rate, the spread between sites would be
# binomial noise and this ratio would be about 1.
same_rate <- glm(outcome ~ 1, family = binomial)
dispersion <- sum(residuals(same_rate, type = "pearson")^2) / df.residual(same_rate)

standard_error <- sqrt(overall * (1 - overall) / d$assisted_clients)
z <- (d$rate - overall) / standard_error
z95 <- qnorm(0.975)
z998 <- qnorm(0.999)
outside_95 <- sum(abs(z) > z95)
outside_998 <- sum(abs(z) > z998)
# The same limits, widened for the spread that is actually there.
outside_95_widened <- sum(abs(z) > z95 * sqrt(dispersion))
outside_998_widened <- sum(abs(z) > z998 * sqrt(dispersion))
spread <- quantile(d$rate, c(0.10, 0.25, 0.50, 0.75, 0.90), names = FALSE)

# ---------------------------------------------------------------- 2. is it the regional labour market?

sum_by_region <- function(x) tapply(x, sites$economic_region, sum, na.rm = TRUE)
has_both <- !is.na(sites$assisted_clients) & !is.na(sites$employed_at_exit)
regions <- data.frame(
  economic_region = sort(unique(sites$economic_region)),
  stringsAsFactors = FALSE
)
key <- regions$economic_region
regions$sites_with_published_clients <- as.vector(sum_by_region(!is.na(sites$assisted_clients))[key])
regions$assisted_clients <- as.vector(sum_by_region(sites$assisted_clients)[key])
regions$employed_at_exit <- as.vector(sum_by_region(ifelse(has_both, sites$employed_at_exit, NA))[key])
regions$assisted_with_both <- as.vector(sum_by_region(ifelse(has_both, sites$assisted_clients, NA))[key])
regions$employment_rate_at_exit <- regions$employed_at_exit / regions$assisted_with_both
regions$region_unemployment_rate <- as.vector(tapply(sites$region_unemployment_rate, sites$economic_region, unique)[key])
regions <- regions[order(regions$region_unemployment_rate), ]
n_regions <- nrow(regions)

# The same slope, tested three ways.
by_unemployment <- glm(outcome ~ region_unemployment_rate, family = binomial, data = d)
slope <- unname(coef(by_unemployment)[2])
odds_ratio <- exp(slope)
# (a) as if every client were an independent draw
p_binomial <- summary(by_unemployment)$coefficients[2, 4]
# (b) allowing for sites differing more than chance, but still treating 253 sites as 253 labour markets
quasi <- summary(glm(outcome ~ region_unemployment_rate, family = quasibinomial, data = d))
p_quasi <- quasi$coefficients[2, 4]
# (c) respecting that there are only eleven labour markets: shuffle the eleven
#     unemployment rates among the regions and see how often a slope this large
#     turns up by chance
set.seed(20261226)
shuffles <- 4999
region_of_site <- match(d$economic_region, regions$economic_region)
shuffled_slopes <- numeric(shuffles)
for (i in seq_len(shuffles)) {
  shuffled <- sample(regions$region_unemployment_rate)[region_of_site]
  shuffled_slopes[i] <- glm.fit(cbind(1, shuffled), outcome, family = binomial())$coefficients[2]
}
p_shuffle <- (sum(abs(shuffled_slopes) >= abs(slope)) + 1) / (shuffles + 1)

rank_test <- cor.test(regions$region_unemployment_rate, regions$employment_rate_at_exit, method = "spearman")
rank_correlation <- unname(rank_test$estimate)
p_rank <- rank_test$p.value

# ---------------------------------------------------------------- 3. where do the differences lie?

# Share of the between-site variation (deviance) accounted for by each thing the
# published data can tell us about a site.
#
# A grouping with many categories picks up some variation by chance alone. With
# sites this spread out, each extra category is expected to take up about one
# dispersion's worth of deviance, so that amount is reported beside each share.
explained <- function(formula) {
  model <- glm(formula, family = binomial, data = d)
  categories <- model$df.null - model$df.residual
  c(share = 1 - deviance(model) / model$null.deviance, by_chance = categories * dispersion / model$null.deviance)
}
factors <- list(
  size = outcome ~ log(assisted_clients),
  unemployment = outcome ~ region_unemployment_rate,
  phase = outcome ~ est_phase,
  region = outcome ~ economic_region,
  sector = outcome ~ sector,
  catchment = outcome ~ catchment_area,
  all = outcome ~ catchment_area + sector + log(assisted_clients)
)
shares <- sapply(factors, explained)
share <- function(name) unname(shares["share", name])
by_chance <- function(name) unname(shares["by_chance", name])

# ---------------------------------------------------------------- guards on the conclusions

stopifnot(
  total_sites == n_sites + without_clients + without_employed,
  dispersion > 3,                    # "sites differ far more than chance"
  outside_95 > 0.2 * n_sites,        # "about a third of sites fall outside the limits"
  slope < 0, p_binomial < 0.001,     # "the naive test finds a clear effect"
  p_shuffle > 0.2, p_rank > 0.2,     # "the eleven regions cannot support it"
  share("region") < 0.10,                        # "region accounts for little of the variation"
  share("region") < 2 * by_chance("region"),     # "barely more than arbitrary groupings would"
  share("sector") > 2 * by_chance("sector"),     # "kind of organization and catchment area go with real differences"
  share("catchment") > 2 * by_chance("catchment"),
  share("all") < 0.40                            # "most of it is not explained by these facts"
)

# ---------------------------------------------------------------- outputs

dir.create(at("analysis", "output"), showWarnings = FALSE, recursive = TRUE)

results <- data.frame(
  measure = c(
    "sites_in_table", "sites_without_client_count", "sites_without_employed_count", "sites_used",
    "sites_without_social_assistance_share",
    "assisted_clients", "employed_at_exit", "overall_rate",
    "site_rate_p10", "site_rate_p25", "site_rate_median", "site_rate_p75", "site_rate_p90",
    "dispersion", "outside_95_limits", "outside_998_limits", "outside_95_widened", "outside_998_widened",
    "regions", "unemployment_slope", "unemployment_odds_ratio",
    "p_binomial", "p_quasibinomial", "p_shuffle", "shuffles", "rank_correlation", "p_rank",
    paste0("share_", colnames(shares)), paste0("by_chance_", colnames(shares))
  ),
  value = c(
    total_sites, without_clients, without_employed, n_sites,
    without_social_assistance_share,
    clients, employed, overall,
    spread,
    dispersion, outside_95, outside_998, outside_95_widened, outside_998_widened,
    n_regions, slope, odds_ratio,
    p_binomial, p_quasi, p_shuffle, shuffles, rank_correlation, p_rank,
    shares["share", ], shares["by_chance", ]
  )
)
results$value <- signif(results$value, 6)
write.csv(results, at("analysis", "output", "results.csv"), row.names = FALSE, quote = FALSE)

region_table <- regions[, c(
  "economic_region", "sites_with_published_clients", "assisted_clients", "employed_at_exit",
  "employment_rate_at_exit", "region_unemployment_rate"
)]
region_table$employment_rate_at_exit <- round(region_table$employment_rate_at_exit, 4)
write.csv(region_table, at("analysis", "output", "regions.csv"), row.names = FALSE, quote = FALSE)

# ---- figure 1: funnel plot
png(at("analysis", "output", "funnel.png"), width = 1800, height = 1100, res = 180)
par(mar = c(4.5, 4.5, 3, 1))
size <- seq(min(d$assisted_clients), max(d$assisted_clients), length.out = 400)
limit <- function(zvalue, widen = 1) zvalue * sqrt(widen * overall * (1 - overall) / size)
beyond <- abs(z) > z95
plot(
  d$assisted_clients, 100 * d$rate,
  pch = 19, cex = 0.7, col = ifelse(beyond, "#c0392b", "#2c6fa3"),
  xlab = "Assisted clients at the site (closed service plans)", ylab = "Employed at exit (%)",
  main = "Each dot is a site. The funnel is where chance alone would put 95% of them.",
  cex.main = 0.95, font.main = 1, ylim = c(20, 100)
)
abline(h = 100 * overall, col = "grey40")
lines(size, 100 * (overall + limit(z95)), lty = 1, col = "grey30")
lines(size, 100 * (overall - limit(z95)), lty = 1, col = "grey30")
lines(size, 100 * (overall + limit(z95, dispersion)), lty = 2, col = "grey30")
lines(size, 100 * (overall - limit(z95, dispersion)), lty = 2, col = "grey30")
legend(
  "bottomright", bty = "n", cex = 0.8,
  legend = c(
    sprintf("%d sites inside the 95%% limits", n_sites - outside_95),
    sprintf("%d sites outside them", outside_95),
    "95% limits if sites differed only by chance",
    "the same limits, widened for the spread actually seen"
  ),
  pch = c(19, 19, NA, NA), lty = c(NA, NA, 1, 2), col = c("#2c6fa3", "#c0392b", "grey30", "grey30")
)
invisible(dev.off())

# ---- figure 2: regions
png(at("analysis", "output", "regions.png"), width = 1800, height = 1100, res = 180)
par(mar = c(4.5, 4.5, 3, 1))
dot <- 0.6 + 3.2 * sqrt(regions$assisted_with_both / max(regions$assisted_with_both))
plot(
  regions$region_unemployment_rate, 100 * regions$employment_rate_at_exit,
  pch = 21, bg = "#2c6fa3", col = "white", cex = dot,
  xlab = "Regional unemployment rate, mean over 2022-23 (%)", ylab = "Employed at exit (%)",
  main = "Eleven economic regions. Dot area follows the number of clients.",
  cex.main = 0.95, font.main = 1,
  xlim = range(regions$region_unemployment_rate) + c(-0.75, 0.35), ylim = c(63, 74)
)
# where each label goes: 1 below, 2 left, 3 above, 4 right
side <- c(
  "Ottawa" = 1, "Stratford-Bruce Peninsula" = 2, "Muskoka-Kawarthas" = 1, "Northeast" = 3,
  "Kingston-Pembroke" = 4, "Northwest" = 4, "Hamilton-Niagara Peninsula" = 1,
  "Kitchener-Waterloo-Barrie" = 1, "London" = 3, "Toronto" = 1, "Windsor-Sarnia" = 3
)
for (i in seq_len(n_regions)) {
  name <- regions$economic_region[i]
  text(
    regions$region_unemployment_rate[i], 100 * regions$employment_rate_at_exit[i], name,
    pos = if (name %in% names(side)) side[[name]] else 3, cex = 0.7, offset = 0.45 + 0.3 * dot[i]
  )
}
abline(h = 100 * overall, col = "grey40", lty = 3)
text(par("usr")[1], 100 * overall, sprintf("All sites: %.1f%%", 100 * overall), pos = 4, cex = 0.7, col = "grey30", offset = 0.4, adj = c(0, -0.6))
invisible(dev.off())

# ---- the report
pct <- function(x, digits = 1) sprintf(paste0("%.", digits, "f%%"), 100 * x)
count <- function(x) format(x, big.mark = ",", trim = TRUE)
pvalue <- function(p) if (p < 0.001) "below 0.001" else sprintf("%.2f", p)

region_rows <- sprintf(
  "| %s | %d | %s | %s | %s | %.2f |",
  regions$economic_region, regions$sites_with_published_clients, count(regions$assisted_clients),
  count(regions$employed_at_exit), pct(regions$employment_rate_at_exit), regions$region_unemployment_rate
)

report <- c(
  "# Is it the local labour market, or the site?",
  "",
  "Employment Service results by service delivery site, Ontario, 2022-23.",
  "",
  "This page is written by `analysis/site_outcomes.R`. Every figure in it is computed when the script runs, and the script stops if the data no longer supports one of the conclusions. Do not edit it by hand.",
  "",
  "## The question",
  "",
  "Sites differ in the share of their clients who are employed when their service plan closes. Before anyone compares sites, two things need answering: are the differences more than chance, and do they just reflect how strong the local labour market is?",
  "",
  "## What was used",
  "",
  sprintf(
    "The pipeline's `gold.site_performance` table has %d sites. %d have no published client count and %d has no published count of clients employed at exit, which leaves %d sites, %s closed service plans and %s clients employed at exit: %s overall. Counts of 5 or less are suppressed by the ministry and are left out, never estimated.",
    total_sites, without_clients, without_employed, n_sites, count(clients), count(employed), pct(overall)
  ),
  "",
  "## 1. Sites differ far more than chance",
  "",
  sprintf(
    "Half the sites sit between %s and %s, and one in ten is below %s.",
    pct(spread[2]), pct(spread[4]), pct(spread[1])
  ),
  "",
  sprintf(
    "If every site had the same underlying rate, sites would still differ a little, because each one is a sample of a few hundred people. That much variation would leave about %d of %d sites outside 95%% limits. In fact %d are outside (%s), and %d are outside limits that chance would breach about once in 500. Measured as variance, the spread between sites is %.1f times what chance alone would give.",
    round(0.05 * n_sites), n_sites, outside_95, pct(outside_95 / n_sites, 0), outside_998, dispersion
  ),
  "",
  "![Funnel plot: employed at exit against site size, with 95% limits](../analysis/output/funnel.png)",
  "",
  "So the differences are real in the statistical sense. That does not make them differences in performance: the published data says nothing about who each site serves.",
  "",
  "## 2. The regional labour market does not explain them",
  "",
  sprintf(
    "Across the %d economic regions the rate runs from %s to %s, while regional unemployment averaged between %.2f%% and %.2f%% over the year.",
    n_regions, pct(min(regions$employment_rate_at_exit)), pct(max(regions$employment_rate_at_exit)),
    min(regions$region_unemployment_rate), max(regions$region_unemployment_rate)
  ),
  "",
  "| Economic region | Sites with a published client count | Assisted clients | Employed at exit | Employed at exit (%) | Unemployment rate (%) |",
  "|---|---|---|---|---|---|",
  region_rows,
  "",
  "This is the same table as `gold.region_fiscal_year` in the lakehouse. A test compares the two, and the query in `sql/region_outcomes_and_unemployment.sql` returned the same eleven rows in Databricks.",
  "",
  "![Employed at exit against the regional unemployment rate, eleven regions](../analysis/output/regions.png)",
  "",
  sprintf(
    "Sites in regions with higher unemployment do place slightly fewer clients: the odds of being employed at exit are %.1f%% lower for each extra point of unemployment. Whether that is more than chance depends entirely on how the question is put.",
    100 * (1 - odds_ratio)
  ),
  "",
  "| How the same slope is tested | What it assumes | p-value |",
  "|---|---|---|",
  sprintf("| Binomial regression on %d sites | Every client is an independent draw | %s |", n_sites, pvalue(p_binomial)),
  sprintf("| The same, allowing for the extra spread between sites | %d sites are %d separate labour markets | %s |", n_sites, n_sites, pvalue(p_quasi)),
  sprintf("| Shuffling the %d regional rates among the regions, %s times | There are %d labour markets | %s |", n_regions, count(shuffles), n_regions, pvalue(p_shuffle)),
  sprintf("| Rank correlation across the %d regions (%.2f) | There are %d labour markets | %s |", n_regions, rank_correlation, n_regions, pvalue(p_rank)),
  "",
  sprintf(
    "The first line would be reported as a strong finding. It is not one. Unemployment is measured for a region, so the evidence about it comes from %d regions, not %d sites, and with %d regions a slope this size turns up by chance about %s of the time. One year and eleven regions are not enough to say whether the regional labour market moves these rates.",
    n_regions, n_sites, n_regions, pct(p_shuffle, 0)
  ),
  "",
  "## 3. Most of the difference is between sites in the same place",
  "",
  "Share of the variation between sites that goes with each basic fact about a site: where it is, what kind of organization runs it and how big it is. A grouping with many categories picks up some variation by chance alone, so that amount is shown beside each share.",
  "",
  "| What is known about the site | Share of the variation | Expected by chance alone |",
  "|---|---|---|",
  sprintf("| Size (number of clients) | %s | %s |", pct(share("size")), pct(by_chance("size"))),
  sprintf("| Regional unemployment rate | %s | %s |", pct(share("unemployment")), pct(by_chance("unemployment"))),
  sprintf("| Rollout phase of the new employment services model | %s | %s |", pct(share("phase")), pct(by_chance("phase"))),
  sprintf("| Economic region | %s | %s |", pct(share("region")), pct(by_chance("region"))),
  sprintf("| Kind of organization, as published | %s | %s |", pct(share("sector")), pct(by_chance("sector"))),
  sprintf("| Ministry catchment area | %s | %s |", pct(share("catchment")), pct(by_chance("catchment"))),
  sprintf("| Catchment area, kind of organization and size together | %s | %s |", pct(share("all")), pct(by_chance("all"))),
  "",
  sprintf(
    "Economic region goes with %s of the variation, barely more than the %s that any split of the sites into %d groups would pick up. Catchment area and kind of organization go with real differences. Even so, the three facts together leave %s of the variation unaccounted for: it lies between sites of the same kind in the same catchment area.",
    pct(share("region")), pct(by_chance("region")), n_regions, pct(1 - share("all"))
  ),
  "",
  sprintf(
    "The published data cannot say why. The likely candidates are who each site serves, how outcomes are followed up and recorded, and local conditions at a finer scale than a region. The one published hint about clients, the share on social assistance, is a lower bound and is missing for %d of the %d sites, so it is left out here.",
    without_social_assistance_share, n_sites
  ),
  "",
  "## What this means for anyone using these figures",
  "",
  "- **Do not rank sites on the raw rate.** The differences are too large to be chance and too poorly explained to be read as performance.",
  sprintf(
    "- **Use limits that match the spread.** With limits widened for the variation actually seen, %d sites fall outside the 95%% band and %d outside the 1-in-500 band: a short list for a closer look, not a league table.",
    outside_95_widened, outside_998_widened
  ),
  "- **Test a regional factor on regions.** A site-level model made a regional effect look certain. The shuffle test is the one that matches how the data was produced.",
  "",
  "## Limits",
  "",
  "- One fiscal year. Nothing here says how a site or a region changes over time.",
  "- Eleven regions is very little to learn from, and two of them have four sites or fewer in this data.",
  "- The counts are closed service plans, not people, and employment is recorded at exit only.",
  "- 2022-23 was a transition year: some catchment areas moved to the new employment services model during it, which is part of what catchment area and rollout phase are picking up.",
  "- These are associations in one year of published totals. Nothing here is a cause, and no site is named: this is not an assessment of any service provider.",
  "",
  "## Reproducing it",
  "",
  "`Rscript analysis/site_outcomes.R` from the repository root, with base R and no packages. The main figures are also recomputed in Python by `tests/test_site_analysis.py`, so two implementations have to agree."
)
writeLines(report, at("docs", "site-analysis.md"), useBytes = TRUE)

cat(sprintf("%s on %s\n", R.version.string, R.version$platform))
cat(sprintf(
  "%d sites, overall %s, dispersion %.2f. Slope p-values: binomial %s, quasi %.3f, shuffle %.3f.\n",
  n_sites, pct(overall), dispersion, pvalue(p_binomial), p_quasi, p_shuffle
))
