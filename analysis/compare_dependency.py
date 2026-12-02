#!/usr/bin/env python3
import pandas as pd
import numpy as np
import pymc as pm

from argparse import ArgumentParser
from pathlib import Path

from dask import compute, delayed  #for parallelization


# Use this fit unchanged throughout the exercise.
def fit(gene, is_cohort, score, cohort):
    is_cohort, score = np.asarray(is_cohort, dtype=float), np.asarray(score, dtype=float)
    n_cohort = int(is_cohort.sum())

    with pm.Model():
        baseline = pm.Normal("baseline")
        difference = pm.Normal("difference")
        pm.Normal("score", baseline + difference * is_cohort, pm.HalfNormal("sigma"), observed=score)
        draws = pm.sample(500, tune=500, chains=4, cores=1, random_seed=42, progressbar=False)

    lower, median, upper = np.quantile(draws.posterior["difference"].values, [0.025, 0.5, 0.975])
    return dict(gene=gene, cohort=cohort, n_luad=len(score) - n_cohort, n_cohort=n_cohort,
                lower=lower, median=median, upper=upper)


GENES = ("KRAS", "PIK3CA")
COHORT = "BRCA"



def main():
    # Read settings from the command line.
    parser = ArgumentParser()
    parser.add_argument("cohort")
    parser.add_argument("genes", nargs="+")
    parser.add_argument("--data-dir", type=Path, default=Path("../data"))
    parser.add_argument("--workers", type=int, choices=range(1,6), default=1)

    args = parser.parse_args()

    if args.cohort == "LUAD":
        parser.error("Choose a comparison cohort other than LUAD.")

    if len(args.genes) != len(set(args.genes)):
        parser.error("Provide each gene only once.")

    # Read the two metadata columns we need.
    models = pd.read_csv(
        args.data_dir / "Model.csv",
        usecols=["ModelID", "OncotreeCode"],
    )

    # Keep the baseline and requested comparison cohort.
    models = models[
        models["OncotreeCode"].isin(["LUAD", args.cohort])
    ].copy()

    if set(models["OncotreeCode"]) != {"LUAD", args.cohort}:
        parser.error("The metadata must contain both requested cohorts.")

    # Inspect the matrix header without loading its data.
    matrix_path = args.data_dir / "CRISPRGeneEffect.csv"
    header = pd.read_csv(matrix_path, nrows=0).columns.tolist()

    # The first matrix column contains the model IDs.
    id_column = header[0]

    # Match requested symbols to headers such as "KRAS (3845)".
    gene_columns = {}
    for gene in args.genes:
        matches = [
            column
            for column in header[1:]
            if column.partition(" (")[0] == gene
        ]
        if len(matches) != 1:
            parser.error(
                f"Expected exactly one matrix column for {gene}; "
                f"found {len(matches)}."
            )
        gene_columns[gene] = matches[0]

    # Load only model IDs and the requested gene columns.
    scores = pd.read_csv(
        matrix_path,
        usecols=[id_column, *gene_columns.values()],
    )

    scores = scores.rename(
        columns={
            id_column: "ModelID",
            **{
                column: gene
                for gene, column in gene_columns.items()
            },
        }
    )

    # Check IDs before joining.
    for name, frame in [("metadata", models), ("scores", scores)]:
        if frame["ModelID"].isna().any():
            raise ValueError(f"Missing ModelID in {name}.")
        if frame["ModelID"].duplicated().any():
            raise ValueError(f"Duplicate ModelID in {name}.")

    joined = models.merge(
        scores,
        on="ModelID",
        how="inner",
        validate="one_to_one",
    )

    print(
        f"Selected metadata models: {len(models)}; "
        f"models matched to score matrix: {len(joined)}"
    )

    # Before reshaping, each matched model must have one row.
    assert joined["ModelID"].is_unique

    # Turn gene columns into rows.
    tidy = joined.melt(
        id_vars=["ModelID", "OncotreeCode"],
        value_vars=args.genes,
        var_name="gene",
        value_name="score",
    )

    # Remove missing measurements.
    tidy = tidy.dropna(subset=["score"])

    # LUAD = 0; requested comparison cohort = 1.
    tidy["is_cohort"] = (
        tidy["OncotreeCode"] == args.cohort
    ).astype(int)

    print(
        tidy.groupby(["gene", "OncotreeCode"])
        .size()
        .unstack(fill_value=0)
    )

    # Collect the input for each fit.
    groups = dict(tuple(tidy.groupby("gene", sort=False)))
    inputs = []

    for gene in args.genes:
        if gene not in groups:
            raise ValueError(f"No measured scores for {gene}.")

        group = groups[gene]

        if group["is_cohort"].nunique() != 2:
            raise ValueError(
                f"{gene} needs measured scores in both cohorts."
            )

        inputs.append(
            (
                gene,
                group["is_cohort"].to_numpy(),
                group["score"].to_numpy(),
                args.cohort,
            )
        )

    # First implement the fits as a serial loop.
    tasks = [delayed(fit)(*values) for values in inputs]

    results = compute(
        *tasks,
        scheduler="processes",
        num_workers=args.workers,
        chunksize=1,
    )

    output = f"compare_dependency-{args.cohort}.tsv"
    pd.DataFrame(results).to_csv(output, sep="\t", index=False)
    print(f"Wrote {output}")


if __name__ == "__main__":
    main()