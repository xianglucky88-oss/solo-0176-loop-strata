"""Ordinary gradient of the batch greatest predictable step in the vertex scores."""
from .eps import Eps
from .forecast import sample_profile
from .merge import _lift_segment, _merge


def _gradient(samples, profiles, k, max_events, max_operations):
    ids = tuple(profile.sample_id for profile in profiles)
    cap = profiles[0].limit
    dim = profiles[0].dimension
    base_step = _merge(ids, tuple(profile.segments for profile in profiles), k, cap)[2]
    lifted = [tuple(_lift_segment(segment) for segment in profile.segments)
              for profile in profiles]
    gradient = {}
    for index, sample in enumerate(samples):
        for vertex in range(len(sample.scores)):
            pair = []
            for sign in (1, -1):
                perturbed = sample_profile(sample.sample_id, sample.maximal_cells,
                                           sample.scores, sample.direction, dim, cap,
                                           perturb=(vertex, sign),
                                           max_events=max_events, max_operations=max_operations)
                trial = list(lifted)
                trial[index] = perturbed.segments
                step = _merge(ids, tuple(trial), k, Eps(cap))[2]
                if step.value != base_step:
                    # The step itself jumps under this perturbation (a tied
                    # event splits), so it is not even continuous here.
                    return None
                pair.append(sign * step.coeff)
            if pair[0] != pair[1]:
                return None
            gradient[(sample.sample_id, vertex)] = pair[0]
    return gradient


def batch_step_gradient(samples, k, dim, limit, *, max_events=100_000, max_operations=2_000_000):
    """Gradient of the batch greatest predictable step in every vertex score.

    Direction and limit stay fixed. The result maps ``(sample_id, vertex)`` to
    an exact rational, or is ``None`` when two-sided perturbations of some
    score do not share one first-order approximation, i.e. the step is not
    differentiable there.
    """
    samples = tuple(samples)
    if not samples or len({sample.sample_id for sample in samples}) != len(samples):
        raise ValueError('empty batch or repeated sample id')
    if type(k) is not int or not 1 <= k <= len(samples):
        raise ValueError('invalid batch size')
    profiles = tuple(sample_profile(sample.sample_id, sample.maximal_cells, sample.scores,
                                    sample.direction, dim, limit,
                                    max_events=max_events, max_operations=max_operations)
                     for sample in samples)
    return _gradient(samples, profiles, k, max_events, max_operations)
