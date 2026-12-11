"""One logical training step for the topological regularizer."""
from dataclasses import dataclass

from .forecast import sample_profile
from .gradient import _gradient
from .merge import BatchForecast, _merge


@dataclass(frozen=True)
class TopoSample:
    """One training sample: a fixed complex, vertex scores and a direction."""
    sample_id: object
    maximal_cells: tuple
    scores: tuple
    direction: tuple


@dataclass(frozen=True)
class StepReport:
    """Per-sample forecasts, the batch forecast and the step gradient."""
    samples: tuple
    batch: BatchForecast
    gradient: dict | None


def topo_step(samples, k, dim, limit, *, gradient=True, max_events=100_000,
              max_operations=2_000_000):
    """Losses, one-sided rates, greatest predictable steps and the step gradient.

    Every sample is a fixed complex; the single-sample loss is the sum of the
    lengths of all finite persistence intervals in dimension ``dim`` and the
    batch loss is the equal-weight mean of the ``k`` largest sample losses.
    Each greatest predictable step is the largest step within ``limit`` over
    which the true loss still equals the linear prediction made from the
    initial one-sided rate: a later re-intersection never extends it, while
    barcode or selection changes that keep the loss on the prediction never
    cut it short. Vertex scores, direction entries and the limit are taken as
    the exact rationals the floats represent, and every returned number is an
    exact rational. ``gradient`` holds the ordinary gradient of the batch
    greatest predictable step in the original vertex scores (direction and
    limit fixed), or is ``None`` when two-sided perturbations do not share one
    first-order approximation; pass ``gradient=False`` to skip computing it.
    """
    samples = tuple(sample if isinstance(sample, TopoSample) else TopoSample(*sample)
                    for sample in samples)
    if not samples or len({sample.sample_id for sample in samples}) != len(samples):
        raise ValueError('empty batch or repeated sample id')
    if type(k) is not int or not 1 <= k <= len(samples):
        raise ValueError('invalid batch size')
    if type(dim) is not int or dim < 0:
        raise ValueError('invalid dimension')
    profiles = tuple(sample_profile(sample.sample_id, sample.maximal_cells, sample.scores,
                                    sample.direction, dim, limit,
                                    max_events=max_events, max_operations=max_operations)
                     for sample in samples)
    loss, slope, max_step, selected = _merge(tuple(p.sample_id for p in profiles),
                                             tuple(p.segments for p in profiles),
                                             k, profiles[0].limit)
    gradient = _gradient(samples, profiles, k, max_events, max_operations) if gradient else None
    return StepReport(profiles, BatchForecast(loss, slope, max_step, selected), gradient)
