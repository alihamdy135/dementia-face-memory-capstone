# Dataset Used for Evaluation

## Dataset and purpose

The evaluation used the **FEI Face Database**, containing 2,800 original color images of 200 people. The source files are already present locally at:

```text
../../private_data/fei_original/
```

The `fei_original` entry in this folder is a local-only symlink to that existing data directory. The dataset is used for a fixed-image benchmark; it was **not used to train or fine-tune YuNet or SFace**. Both are pretrained OpenCV Zoo models.

## Evaluation split

- 100 enrolled identities; 4 gallery, 5 validation, and 5 test images per identity.
- 50 validation-only unknown identities and 50 separate test-only unknown identities; 14 images per unknown identity.
- 500 known and 700 unknown test queries.
- Person-level deterministic split seed `20261108`; exact duplicates and within-person near-duplicates were screened so image groups stayed within one split.
- FEI does not provide documented capture-session IDs or camera/lens metadata, so the benchmark is image-level and has no session grouping.

## License and handling

Use FEI only under the source's research terms. The source page says redistribution or reproduction of the database is not permitted. For that reason, this handoff does not copy or publish the 2,800 images, the original archives, or the detailed manifest. If the local symlink is absent on another machine, download the data only from the [official FEI Face Database page](https://fei.edu.br/~cet/facedatabase.html) and follow its current terms.

Keep participant images, manifests, detailed per-image reports, and consent records out of GitHub. See the project [`data-collection guide`](../../docs/data-collection.md).
