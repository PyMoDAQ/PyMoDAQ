"""The Bayesian algorithm, without an optimizer"""
from pymodaq.extensions.bayesian.utils import BayesianAlgorithm


def test_a_point_measured_twice_is_not_an_error():
    """Once near the optimum, or with the optimum on a bound, the same point can be proposed again: with a noisy
    measurement it is a new information. The run was paused by 'Data point [0.] is not unique'"""
    algorithm = BayesianAlgorithm(ini_random=1, bounds={'x': (0., 10.)}, actuators=['x'])
    algorithm.set_prediction_function('ucb')
    for fitness in (1., 1.2):
        algorithm._next_point = {'x': 0.}
        algorithm.tell(fitness)
    assert algorithm.best_fitness == 1.2 and algorithm.best_individual == {'x': 0.}

    algorithm._next_point = {'x': 5.}
    algorithm.tell(0.5)
    algorithm._algo._gp.fit(algorithm._algo.space.params, algorithm._algo.space.target)  # what a suggestion does
    assert 0. <= algorithm.prediction_ask()['x'] <= 10.
