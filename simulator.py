import math
import skyfield
from skyfield.api import load, wgs84, EarthSatellite, Topos
from skyfield.framelib import itrs
from datetime import datetime, date, time, timezone,timedelta
import time
import numpy as np
import pandas as pd
import random
import csv
import os

import sys


light_speed = 299.792458 # km/ms
earth_rad = 6371 # km
victim_velocity = 0.05 #km/s
direction = 90.0 # angle -> east

def read_tle(filename, tle_type):
    '''
    1: all satellites
    2: DTC satellites
    3: non-DTC satellites
    '''
    sats = []
    with open(filename) as f:
        while True:
            sat_id = f.readline().strip()
            if sat_id=='': break
            line1 = f.readline().strip()
            line2 = f.readline().strip()
            if tle_type==1 or (tle_type==2 and 'DTC' in sat_id) or (tle_type==3 and not 'DTC' in sat_id):
                sats.append(EarthSatellite(line1, line2, sat_id))

    return sats

def cal_dis(sat_cbf, ue_cbf):
    return np.sqrt(np.sum(np.square(sat_cbf-ue_cbf),axis=1))      

def to_cbf(lat, lon, alt):
    '''
    transform (latitude, longitude, altitude) to cbf
    '''
    cbf = list(wgs84.latlon(lat, lon, alt * 1000).itrs_xyz.km)  # unit of m
    return cbf

def gen_loc(ue_loc_file, ue_num):
    # randomly generate ue_num locations, save in ue_loc_file
    ue_loc = []
    for _ in range(ue_num):
        # set the range of UE location, you can change it to fit the coverage of a constellation
        lat = random.uniform(25, 50)
        lon = random.uniform(-130, -70)
        ue_loc.append([lat, lon])
    ue_loc = pd.DataFrame(ue_loc, columns=['lat','lon'])
    ue_loc.to_csv(ue_loc_file, index=False)
    return

def gen_trace(ue_loc_file, ue_num, interval, duration, tle_file, tle_type, samples):
    # generate traces of delay, delta delay and Doppler shift clues
    t0 = time.time()
    ts = load.timescale()
    sats = read_tle(tle_file,tle_type)  # read TLE data
    ue_locs = pd.read_csv(ue_loc_file)  # read UE locations

    # set the time of simulation
    t_ts = ts.utc(2025, 4, 8, 0, 0, range(0, duration, interval))
    sats_info = []
    for idx, sat in enumerate(sats):
        geocentric = sat.at(t_ts)
        subpoint = wgs84.subpoint(geocentric)
        sat_info = {
            'lat': subpoint.latitude.degrees, 
            'lon': subpoint.longitude.degrees,
            'alt': subpoint.elevation.km,
            'cbf': subpoint.itrs_xyz.km.T,
            'vel': geocentric.frame_xyz_and_velocity(itrs)[1].km_per_s.T, 
        }
        sats_info.append(sat_info)



    trace_delay = []
    trace_delta_delay = []
    trace_doppler = []

    trace_delay_max = []
    trace_delta_delay_max = []
    trace_doppler_max = []
    
    for ue_idx in range(ue_num):
        ue_cbf = wgs84.latlon(ue_locs['lat'][ue_idx], ue_locs['lon'][ue_idx], 0).itrs_xyz.km

        latencies = []
        for idx in range(len(sats_info)):
            dis = cal_dis(sats_info[idx]['cbf'], ue_cbf)
            latency = dis/light_speed # ms
            latencies.append(latency)   
        latencies = np.array(latencies)
        # select the nearest satellite to offer service
        connected_sat_min = latencies.argmin(axis=0)
        farthest_delay = 0
        # get max delay possible before going over horizon
        for s in sats_info:
            height = s['alt']
            curr_delay = np.max((np.sqrt(pow((earth_rad + height),2) - pow(earth_rad,2))) / light_speed)
            farthest_delay = max(curr_delay, farthest_delay)

        # remove sats that have greater delay than possible
        new_latencies = latencies
        for i in range(new_latencies.shape[0]):
            for j in range(new_latencies.shape[1]):
                delay = new_latencies[i][j]
                if delay > farthest_delay:
                    new_latencies[i][j] = -math.inf

        connected_sat_max = new_latencies.argmax(axis=0)

        # victim starting position
        start_lat = ue_locs['lat'][ue_idx]
        start_lon = ue_locs['lon'][ue_idx]
        
        for time_idx in range(duration//interval):

            delta = time_idx * interval
            total_distance = (victim_velocity * delta) * math.sin(math.radians(direction))

            new_lon = start_lon + (total_distance / (earth_rad * math.cos(math.radians(start_lat)))) * (180 / math.pi)
            new_lat = start_lat # only moving east

            # convert to xyz coords
            ue_cbf = wgs84.latlon(new_lat, new_lon, 0).itrs_xyz.km

            updated_latencies = []
            for idx in range(len(sats_info)):
                dis = cal_dis(sats_info[idx]['cbf'], ue_cbf)
                latency = dis/light_speed # ms
                updated_latencies.append(latency)
            updated_latencies = np.array(updated_latencies) 

            connected_sat_min = updated_latencies.argmin(axis=0)
            s = connected_sat_min[time_idx]

            #computing east and north vectors
            east_vec = [-math.sin(math.radians(new_lon)), math.cos(math.radians(new_lon)), 0]
            north_vec = [-math.sin(math.radians(new_lat))*math.cos(math.radians(new_lon)), -math.sin(math.radians(new_lat))*math.sin(math.radians(new_lon)),math.cos(math.radians(new_lat))]

            # veclocity accounted with direction
            velocity_vec = [(victim_velocity * math.sin(math.radians(direction)) * east_vec[0]) + (victim_velocity * math.cos(math.radians(direction)) * north_vec[0]),
                            (victim_velocity * math.sin(math.radians(direction)) * east_vec[1]) + (victim_velocity * math.cos(math.radians(direction)) * north_vec[1]),
                            (victim_velocity * math.sin(math.radians(direction)) * east_vec[2]) + (victim_velocity * math.cos(math.radians(direction)) * north_vec[2])]

            x = sats_info[s]['cbf'][time_idx][0]
            y = sats_info[s]['cbf'][time_idx][1]
            z = sats_info[s]['cbf'][time_idx][2]
            delay = updated_latencies[s][time_idx]
            vx = sats_info[s]['vel'][time_idx][0]
            vy = sats_info[s]['vel'][time_idx][1]
            vz = sats_info[s]['vel'][time_idx][2]
            freq = 1622000000 # set frequency
            dop = sum((sats_info[s]['vel'][time_idx] - velocity_vec)*(ue_cbf-sats_info[s]['cbf'][time_idx])*freq/(delay*light_speed*light_speed*1e3)) 

            # simulate random systematic error 
            delay = delay * (1+ random.uniform(-0.05, 0.05)/100)
            
            dop = dop * (1+ random.uniform(-0.05, 0.05)/100)
        
            if time_idx>0:
                trace_delta_delay.append([trace_delay[-1][0],trace_delay[-1][1],trace_delay[-1][2],x,y,z,delay-trace_delay[-1][3]])
            trace_delay.append([x,y,z,delay])
            trace_doppler.append([x,y,z,vx,vy,vz,freq,dop])

        # connect_sat_max version
        for time_idx in range(duration//interval):

                delta = time_idx * interval
                total_distance = (victim_velocity * delta) * math.sin(math.radians(direction))
                
                new_lon = start_lon + (total_distance / (earth_rad * math.cos(math.radians(start_lat)))) * (180 / math.pi)
                new_lat = start_lat # only moving east
                
                # convert to xyz coords
                ue_cbf = wgs84.latlon(new_lat, new_lon, 0).itrs_xyz.km
                
                updated_latencies = []
                for idx in range(len(sats_info)):
                    dis = cal_dis(sats_info[idx]['cbf'], ue_cbf)
                    latency = dis/light_speed # ms
                    updated_latencies.append(latency)
                updated_latencies = np.array(updated_latencies) 

                farthest_delay = 0
                # get max delay possible before going over horizon
                for s in sats_info:
                    height = s['alt']
                    curr_delay = np.max((np.sqrt(pow((earth_rad + height),2) - pow(earth_rad,2))) / light_speed)
                    farthest_delay = max(curr_delay, farthest_delay)
                
                # remove sats that have greater delay than possible
                new_latencies = updated_latencies
                for i in range(new_latencies.shape[0]):
                    for j in range(new_latencies.shape[1]):
                        delay = new_latencies[i][j]
                        if delay > farthest_delay:
                            new_latencies[i][j] = -math.inf
                
                connected_sat_max = new_latencies.argmax(axis=0)
                
                s = connected_sat_max[time_idx]
                
                #computing east and north vectors
                east_vec = [-math.sin(math.radians(new_lon)), math.cos(math.radians(new_lon)), 0]
                north_vec = [-math.sin(math.radians(new_lat))*math.cos(math.radians(new_lon)), -math.sin(math.radians(new_lat))*math.sin(math.radians(new_lon)),math.cos(math.radians(new_lat))]
                
                # veclocity accounted with direction
                velocity_vec = [(victim_velocity * math.sin(math.radians(direction)) * east_vec[0]) + (victim_velocity * math.cos(math.radians(direction)) * north_vec[0]),
                                (victim_velocity * math.sin(math.radians(direction)) * east_vec[1]) + (victim_velocity * math.cos(math.radians(direction)) * north_vec[1]),
                                (victim_velocity * math.sin(math.radians(direction)) * east_vec[2]) + (victim_velocity * math.cos(math.radians(direction)) * north_vec[2])]
                
                s = connected_sat_max[time_idx]
                x = sats_info[s]['cbf'][time_idx][0]
                y = sats_info[s]['cbf'][time_idx][1]
                z = sats_info[s]['cbf'][time_idx][2]
                delay = updated_latencies[s][time_idx]
                vx = sats_info[s]['vel'][time_idx][0]
                vy = sats_info[s]['vel'][time_idx][1]
                vz = sats_info[s]['vel'][time_idx][2]
                freq = 1622000000 # set frequency
                dop = sum((sats_info[s]['vel'][time_idx] - velocity_vec)*(ue_cbf-sats_info[s]['cbf'][time_idx])*freq/(delay*light_speed*light_speed*1e3)) 
        
                # simulate random systematic error 
                delay = delay * (1+ random.uniform(-0.05, 0.05)/100)
                dop = dop * (1+ random.uniform(-0.05, 0.05)/100)
                
                if time_idx>0:
                    trace_delta_delay_max.append([trace_delay_max[-1][0],trace_delay_max[-1][1],trace_delay_max[-1][2],x,y,z,delay-trace_delay_max[-1][3]])
                trace_delay_max.append([x,y,z,delay])
                trace_doppler_max.append([x,y,z,vx,vy,vz,freq,dop])

    trace_delay_max = pd.DataFrame(trace_delay_max, columns=['x','y','z','delay'])
    trace_delay_max.to_csv(f'examples/trace_delay_max_{ue_num}_interval_{interval}_samples_{samples}.csv', index=False)
    trace_delta_delay_max = pd.DataFrame(trace_delta_delay_max, columns=['x1','y1','z1','x2','y2','z2','delta'])
    trace_delta_delay_max.to_csv(f'examples/trace_delta_delay_max_{ue_num}_interval_{interval}_samples_{samples}.csv', index=False)
    trace_doppler_max = pd.DataFrame(trace_doppler_max, columns=['x','y','z','vx','vy','vz','freq','doppler'])
    trace_doppler_max.to_csv(f'examples/trace_doppler_max_{ue_num}_interval_{interval}_samples_{samples}.csv', index=False)

    trace_delay = pd.DataFrame(trace_delay, columns=['x','y','z','delay'])
    trace_delay.to_csv(f'examples/trace_delay_{ue_num}_interval_{interval}_samples_{samples}.csv', index=False)
    trace_delta_delay = pd.DataFrame(trace_delta_delay, columns=['x1','y1','z1','x2','y2','z2','delta'])
    trace_delta_delay.to_csv(f'examples/trace_delta_delay_{ue_num}_interval_{interval}_samples_{samples}.csv', index=False)
    trace_doppler = pd.DataFrame(trace_doppler, columns=['x','y','z','vx','vy','vz','freq','doppler'])
    trace_doppler.to_csv(f'examples/trace_doppler_{ue_num}_interval_{interval}_samples_{samples}.csv', index=False)

        

def main(ue_num, interval, samples):
    # set the user location file
    ue_loc_file = f'inputs/ue_loc_{ue_num}_interval_{interval}_samples_{samples}.csv'
    if not os.path.exists(ue_loc_file): gen_loc(ue_loc_file=ue_loc_file, ue_num=ue_num)

    tle_type = 2 # use DTC satellites only
    tle_file = 'TLE/Starlink.txt'
    
    duration = interval*samples # monitoring duration
    gen_trace(ue_loc_file, ue_num, interval, duration, tle_file, tle_type, samples)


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

    main(ue_num, interval, samples)