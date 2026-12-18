# Price providers

ServeCheck fetches on-demand prices from each provider's API when the server starts and every 24 hours after that
(see [configuration](configuration.md)). Nothing is scraped, and no price data is stored in this repository.

Each price becomes an *offer*: a GPU, a GPU count, an hourly price for the whole instance, and a region. When a
provider rents a GPU only in larger instances (say 8 GPUs), a 1-GPU setup is priced as 1/8 of that instance and marked
"share of a larger instance". Such setups are not recommended unless you switch that on, because you cannot rent them.

Check the state of each provider in the UI (the price sources button in the header), with `servecheck prices status`,
or at `/api/v1/meta`.

## GPU mapping

ServeRoofline models specific parts. Each adapter maps the provider's names to ServeRoofline keys strictly, and leaves
out anything that differs in memory, bandwidth or interconnect:

| ServeRoofline key | Priced | Left out on purpose |
|---|---|---|
| `h100` | H100 SXM 80 GB | H100 PCIe, H100 NVL |
| `h200` | H200 SXM 141 GB | H200 NVL |
| `a100` | A100 SXM 80 GB | A100 40 GB, A100 PCIe |
| `b300` | B300 (RunPod: the SXM6 AC part) | GB200, GB300 |
| `rtx6000pro` | RTX PRO 6000 Blackwell Server Edition | Workstation and Max-Q editions |
| `rtxpro4500` / `rtxpro4500ws` | Server Edition / Workstation | |

## Azure

- API: [Azure Retail Prices](https://learn.microsoft.com/rest/api/cost-management/retail-prices/azure-retail-prices). No key.
- Prices: pay-as-you-go Linux VMs; spot, low-priority and Windows prices are ignored. The cheapest region wins.
- VM sizes: `ND96isr_H100_v5`, `ND96isr_H200_v5`, `ND96isr_MI300X_v5`, `ND96amsr_A100_v4`, all with 8 GPUs.
- Availability: not published.
- Terms: [Microsoft licensing terms](https://www.microsoft.com/licensing/terms).

## Oracle Cloud (OCI)

- API: the public price list at `apexapps.oracle.com/pls/apex/cetools/api/v1/products/`. No key.
- Prices: pay-as-you-go, per GPU-hour, the same in every region. Each is multiplied by the GPUs in the bare-metal shape
  (`BM.GPU.H100.8` and the like; `BM.GPU.L40S.4` has 4). Commitment, Cloud@Customer and VMware prices are ignored.
- Availability: not published.
- Terms: [Oracle terms](https://www.oracle.com/legal/terms.html).

## Vast.ai (marketplace)

- API: [search offers](https://docs.vast.ai/api-reference/search/search-offers). No key.
- Independent hosts set their own prices, and the cheapest listing is often unreliable. So the price for each GPU and
  count is the **25th percentile** of verified, rentable, on-demand offers with reliability ≥ 0.97, and it is used
  only when there are at least 2 such offers. The UI marks these rows "Marketplace price".
- The API returns at most 64 offers per query, so each GPU is queried separately.
- Terms: [Vast.ai terms](https://vast.ai/terms).

## RunPod

- API: [REST v2 GPU catalog](https://docs.runpod.io/api-reference-v2/catalog/list-gpu-types). Needs
  `RUNPOD_API_KEY` with the `catalog:read` scope. RunPod's v1 REST and GraphQL APIs are deprecated and not used.
- Prices are per GPU-hour, so a pod with n GPUs costs n times that, up to the GPU's `maxCount`. Secure Cloud prices are
  offers of kind cloud; Community Cloud prices are marked marketplace.
- GPU ids were checked against RunPod's catalog on 2026-12-18. The response handling follows the API reference and has
  not yet run against a live key.
- Terms: [RunPod terms](https://www.runpod.io/legal/terms-of-service).

## Lambda

- API: [Lambda Cloud API](https://docs.lambda.com/api/cloud), `GET /api/v1/instance-types`. Needs `LAMBDA_API_KEY`.
- Prices are per instance. Instances with no capacity right now are still priced and marked as such.
- The GPU descriptions matched are `H100 (80 GB SXM5)`, `H200 (141 GB SXM5)`, `B200 (… GB SXM6)`, `A100 (80 GB SXM4)`
  and `A6000 (48 GB)`. Only the H100 form is confirmed from Lambda's API reference; the others follow the same
  pattern and have not yet run against a live key. If one does not match, that GPU is simply missing from Lambda's
  prices.
- Terms: [Lambda terms](https://lambda.ai/legal/terms-of-service).

## Google Cloud

- API: [Cloud Billing Catalog v1](https://cloud.google.com/billing/docs/how-to/get-pricing-information-api) for
  Compute Engine. Needs `GCP_API_KEY`, sent as a header.
- GPU VMs are billed by component, so each machine type is priced as GPUs + vCPUs + memory from the on-demand SKUs of
  its family: `a3-highgpu-8g` (H100), `a2-ultragpu-1g/2g/4g/8g` (A100 80 GB) and `g2-standard-4/24/48/96` (L4).
  Bundled local SSD is not added; it is under 1% of these machines' price.
- H200 (A3 Ultra), B200 (A4) and A3 High with fewer than 8 GPUs have no on-demand capacity on Google Cloud, so they are
  not offered.
- The SKU matching follows Google's SKU names and has not yet run against a live key.
- Terms: [Google Cloud terms](https://cloud.google.com/terms).

## AWS

- API: [Price List Query API](https://docs.aws.amazon.com/aws-cost-management/latest/APIReference/API_pricing_GetProducts.html),
  through boto3. The data is public, but the API still needs AWS credentials with `pricing:GetProducts`, so AWS is off
  until you set `SERVECHECK_AWS_ENABLED=true` and install the `aws` extra.
- Instance types: `p5.4xlarge`, `p5.48xlarge` (H100), `p5e.48xlarge`, `p5en.48xlarge` (H200), `p6-b200.48xlarge`
  (B200), `p4de.24xlarge` (A100 80 GB), `g6e.*` (L40S) and `g6.*` (L4). Linux, shared tenancy, on-demand; Capacity
  Block prices are excluded. The cheapest of `SERVECHECK_AWS_REGIONS` wins.
- The filters follow the API reference and have not yet run against live credentials.
- Terms: [AWS service terms](https://aws.amazon.com/service-terms/).

## Adding a provider

See [CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-price-provider).
