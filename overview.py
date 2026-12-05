import sys
import pandas as pd

from simulator import main as sim
from analyzer_delay import main as delay
from analyzer_delta_delay import main as delta_delay
from analyzer_doppler import main as doppler

def print_average_diffs(ue_num, interval, samples):
    delay_csv = pd.read_csv(f'examples/result_delay_{ue_num}_interval_{interval}_samples_{samples}.csv')
    print(f'Delay average distance difference: {pd.to_numeric(delay_csv['difdis'], errors='coerce')[::2].sum()/ue_num}')
    delta_delay_csv = pd.read_csv(f'examples/result_delta_delay_{ue_num}_interval_{interval}_samples_{samples}.csv')
    print(f'Delta Delay average distance difference: {pd.to_numeric(delta_delay_csv['difdis'], errors='coerce')[::2].sum()/ue_num}')
    doppler_csv = pd.read_csv(f'examples/result_doppler_{ue_num}_interval_{interval}_samples_{samples}.csv')
    print(f'Doppler average distance difference: {pd.to_numeric(doppler_csv['difdis'], errors='coerce')[::2].sum()/ue_num}')



if __name__ == "__main__":
    # set the number of users
    ue_num = 1
    # set the interval of ghost calls
    interval = 60
    #set the number of samples
    samples = 15

    if len(sys.argv) == 4:
        ue_num = int(sys.argv[1])
        interval = int(sys.argv[2])
        samples = int(sys.argv[3])

    sim(ue_num, interval, samples)
    delay(ue_num, interval, samples)
    delta_delay(ue_num, interval, samples)
    doppler(ue_num, interval, samples)

    print('\n\n\n\n')

    print_average_diffs(ue_num, interval, samples)

    print('Remember to delete old files or there will be issues')

    