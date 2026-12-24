const replay = {
  "validation_count": 28,
  "validation_rmse": {
    "0.02": 1.4865,
    "0.1": 1.4965,
    "0.5": 1.548,
    "2.0": 1.7963
  },
  "selected_penalty": 0.02,
  "signals": [
    "Real consumption",
    "Industrial production",
    "Nonfarm payrolls",
    "Housing starts"
  ],
  "summary": {
    "All quarters": {
      "n": 41,
      "ar": {
        "mae": 4.0188,
        "rmse": 10.2407
      },
      "bridge": {
        "mae": 1.9572,
        "rmse": 3.4844
      },
      "revised": {
        "mae": 2.0627,
        "rmse": 4.1147
      }
    },
    "2015\u20132019": {
      "n": 19,
      "ar": {
        "mae": 0.8633,
        "rmse": 1.0639
      },
      "bridge": {
        "mae": 0.6739,
        "rmse": 0.8044
      },
      "revised": {
        "mae": 0.6401,
        "rmse": 0.771
      }
    },
    "2020\u20132021": {
      "n": 8,
      "ar": {
        "mae": 16.3517,
        "rmse": 23.0089
      },
      "bridge": {
        "mae": 5.6383,
        "rmse": 7.0648
      },
      "revised": {
        "mae": 6.4084,
        "rmse": 8.8093
      }
    },
    "2022\u20132025": {
      "n": 14,
      "ar": {
        "mae": 1.2539,
        "rmse": 1.7521
      },
      "bridge": {
        "mae": 1.5953,
        "rmse": 2.4813
      },
      "revised": {
        "mae": 1.5102,
        "rmse": 2.1048
      }
    }
  },
  "external_summary": {
    "n": 41,
    "median_days_old": 2.0,
    "max_days_old": 10,
    "gdpnow": {
      "mae": 1.0291,
      "rmse": 1.9204
    },
    "ar": {
      "mae": 4.0188,
      "rmse": 10.2407
    },
    "bridge": {
      "mae": 1.9572,
      "rmse": 3.4844
    }
  },
  "excluded": {
    "1997 Q1": "At least one feed has no comparable monthly observations",
    "1997 Q2": "At least one feed has no comparable monthly observations",
    "1997 Q3": "At least one feed has no comparable monthly observations",
    "1997 Q4": "At least one feed has no comparable monthly observations",
    "1998 Q1": "At least one feed has no comparable monthly observations",
    "1998 Q2": "At least one feed has no comparable monthly observations",
    "1998 Q3": "At least one feed has no comparable monthly observations",
    "2003 Q4": "Previous quarter\u2019s GDP unavailable in snapshot",
    "2019 Q1": "At least one feed has no comparable monthly observations",
    "2025 Q3": "No first-release target in Philadelphia Fed archive",
    "2025 Q4": "No first-release target in Philadelphia Fed archive"
  },
  "forecasts": [
    {
      "quarter": "2015 Q1",
      "cutoff": "2015-03-31",
      "actual": 0.2482,
      "history": 63,
      "history_end": "2014 Q3",
      "ar": 2.2934639965567842,
      "bridge": 1.833096784302377,
      "revised": 1.2440065701092475,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2015 Q2",
      "cutoff": "2015-06-30",
      "actual": 2.3219,
      "history": 64,
      "history_end": "2014 Q4",
      "ar": 0.8180125604463351,
      "bridge": 1.4767916826506753,
      "revised": 1.9828854375256233,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2015 Q3",
      "cutoff": "2015-09-30",
      "actual": 1.4923,
      "history": 65,
      "history_end": "2015 Q1",
      "ar": 3.001458787561067,
      "bridge": 2.6964252612065627,
      "revised": 2.105248672160003,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2015 Q4",
      "cutoff": "2015-12-31",
      "actual": 0.6914,
      "history": 66,
      "history_end": "2015 Q2",
      "ar": 2.224910581913468,
      "bridge": 1.2606579768131516,
      "revised": 0.6426179039478226,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2016 Q1",
      "cutoff": "2016-03-31",
      "actual": 0.5378,
      "history": 67,
      "history_end": "2015 Q3",
      "ar": 1.6872747962324874,
      "bridge": 1.8379836802973037,
      "revised": 1.4372860176408249,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2016 Q2",
      "cutoff": "2016-06-30",
      "actual": 1.2182,
      "history": 68,
      "history_end": "2015 Q4",
      "ar": 1.5833195134180231,
      "bridge": 1.5452887111568223,
      "revised": 1.29568711572013,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2016 Q3",
      "cutoff": "2016-09-30",
      "actual": 2.9014,
      "history": 69,
      "history_end": "2016 Q1",
      "ar": 1.686122096545559,
      "bridge": 2.7383193880264876,
      "revised": 2.47418016336839,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2016 Q4",
      "cutoff": "2016-12-31",
      "actual": 1.8735,
      "history": 70,
      "history_end": "2016 Q2",
      "ar": 2.6865333199515513,
      "bridge": 1.7284212519633089,
      "revised": 1.6092444468531648,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2017 Q1",
      "cutoff": "2017-03-31",
      "actual": 0.6941,
      "history": 71,
      "history_end": "2016 Q3",
      "ar": 2.0693796734561465,
      "bridge": 1.915114373788619,
      "revised": 2.269600547777541,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2017 Q2",
      "cutoff": "2017-06-30",
      "actual": 2.5683,
      "history": 72,
      "history_end": "2016 Q4",
      "ar": 1.7194590082883026,
      "bridge": 2.1511793012074736,
      "revised": 2.8834090719567325,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2017 Q3",
      "cutoff": "2017-09-30",
      "actual": 2.9875,
      "history": 73,
      "history_end": "2017 Q1",
      "ar": 2.6104615573949332,
      "bridge": 2.459471911809797,
      "revised": 1.970558736299071,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2017 Q4",
      "cutoff": "2017-12-31",
      "actual": 2.555,
      "history": 74,
      "history_end": "2017 Q2",
      "ar": 2.7459478885177826,
      "bridge": 3.627236598868616,
      "revised": 3.6378564348332336,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2018 Q1",
      "cutoff": "2018-03-31",
      "actual": 2.3176,
      "history": 75,
      "history_end": "2017 Q3",
      "ar": 2.384933022103376,
      "bridge": 2.4387085258435395,
      "revised": 3.3143784377062966,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2018 Q2",
      "cutoff": "2018-06-30",
      "actual": 4.0595,
      "history": 76,
      "history_end": "2017 Q4",
      "ar": 2.207700431153299,
      "bridge": 3.1621240759818665,
      "revised": 3.086294976349702,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2018 Q3",
      "cutoff": "2018-09-30",
      "actual": 3.5002,
      "history": 77,
      "history_end": "2018 Q1",
      "ar": 3.1965293561867303,
      "bridge": 2.6982381745941595,
      "revised": 2.4271565293600714,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2018 Q4",
      "cutoff": "2018-12-31",
      "actual": 2.5878,
      "history": 78,
      "history_end": "2018 Q2",
      "ar": 2.8712185783883135,
      "bridge": 2.8033940906562127,
      "revised": 1.9880494802470905,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2019 Q2",
      "cutoff": "2019-06-30",
      "actual": 2.055,
      "history": 80,
      "history_end": "2018 Q4",
      "ar": 2.6603242958714652,
      "bridge": 2.2804815927938513,
      "revised": 1.9743560053517681,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2019 Q3",
      "cutoff": "2019-09-30",
      "actual": 1.9188,
      "history": 80,
      "history_end": "2018 Q4",
      "ar": 2.165015168729444,
      "bridge": 2.743546433170898,
      "revised": 2.6181225221745827,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2019 Q4",
      "cutoff": "2019-12-31",
      "actual": 2.0808,
      "history": 81,
      "history_end": "2019 Q2",
      "ar": 2.1992328972985726,
      "bridge": 1.7407546332474344,
      "revised": 1.9971411741144818,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2020 Q1",
      "cutoff": "2020-03-31",
      "actual": -4.7832,
      "history": 82,
      "history_end": "2019 Q3",
      "ar": 2.18272947670367,
      "bridge": 2.9159224629500775,
      "revised": 2.9422680406534845,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2020 Q2",
      "cutoff": "2020-06-30",
      "actual": -32.9038,
      "history": 83,
      "history_end": "2019 Q4",
      "ar": -1.2556887696940264,
      "bridge": -18.0148155653802,
      "revised": -14.876845743550295,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2020 Q3",
      "cutoff": "2020-09-30",
      "actual": 33.0826,
      "history": 84,
      "history_end": "2020 Q1",
      "ar": -14.358162158578123,
      "bridge": 24.824803574105424,
      "revised": 18.724277819837454,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2020 Q4",
      "cutoff": "2020-12-31",
      "actual": 4.0124,
      "history": 85,
      "history_end": "2020 Q2",
      "ar": 33.3617923570783,
      "bridge": 9.039733233097898,
      "revised": 6.3291311839566715,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2021 Q1",
      "cutoff": "2021-03-31",
      "actual": 6.3877,
      "history": 86,
      "history_end": "2020 Q3",
      "ar": 1.3562898612448986,
      "bridge": 3.1503968013553267,
      "revised": 3.1354598323294884,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2021 Q2",
      "cutoff": "2021-06-30",
      "actual": 6.5026,
      "history": 87,
      "history_end": "2020 Q4",
      "ar": 1.317829631102339,
      "bridge": 5.7541058114361405,
      "revised": 6.812146349676452,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2021 Q3",
      "cutoff": "2021-09-30",
      "actual": 2.0163,
      "history": 88,
      "history_end": "2021 Q1",
      "ar": 1.3493063447428044,
      "bridge": 4.464909820180379,
      "revised": 4.507729276094981,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2021 Q4",
      "cutoff": "2021-12-31",
      "actual": 6.8881,
      "history": 89,
      "history_end": "2021 Q2",
      "ar": 2.3615881297158117,
      "bridge": 4.089279747791775,
      "revised": 4.101198922028461,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2022 Q1",
      "cutoff": "2022-03-31",
      "actual": -1.4142,
      "history": 90,
      "history_end": "2021 Q3",
      "ar": 1.3623872806241093,
      "bridge": 3.7535893071584745,
      "revised": 2.2167654646583594,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2022 Q2",
      "cutoff": "2022-06-30",
      "actual": -0.9335,
      "history": 91,
      "history_end": "2021 Q4",
      "ar": 3.1634667115762745,
      "bridge": 5.232880480104416,
      "revised": 4.068655117290355,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2022 Q3",
      "cutoff": "2022-09-30",
      "actual": 2.5656,
      "history": 92,
      "history_end": "2022 Q1",
      "ar": 2.9546369228067584,
      "bridge": 2.192637346428559,
      "revised": 2.4878466959678978,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2022 Q4",
      "cutoff": "2022-12-31",
      "actual": 2.891,
      "history": 93,
      "history_end": "2022 Q2",
      "ar": 2.1735839640231456,
      "bridge": 2.6987311861268894,
      "revised": 2.39151948214393,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2023 Q1",
      "cutoff": "2023-03-31",
      "actual": 1.0626,
      "history": 94,
      "history_end": "2022 Q3",
      "ar": 2.222265305833369,
      "bridge": 0.924466425732539,
      "revised": 1.9619008068438952,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2023 Q2",
      "cutoff": "2023-06-30",
      "actual": 2.4137,
      "history": 95,
      "history_end": "2022 Q4",
      "ar": 2.517023756581556,
      "bridge": 2.0154324181055867,
      "revised": 2.209645437130803,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2023 Q3",
      "cutoff": "2023-09-30",
      "actual": 4.8777,
      "history": 96,
      "history_end": "2023 Q1",
      "ar": 2.343536832479163,
      "bridge": 2.597709187545889,
      "revised": 2.0347679183495044,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2023 Q4",
      "cutoff": "2023-12-31",
      "actual": 3.28,
      "history": 97,
      "history_end": "2023 Q2",
      "ar": 1.7091323281441375,
      "bridge": 1.3840589783865855,
      "revised": 1.6432252000777012,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2024 Q1",
      "cutoff": "2024-03-31",
      "actual": 1.5897,
      "history": 98,
      "history_end": "2023 Q3",
      "ar": 2.1330721564966972,
      "bridge": 1.8490988899211784,
      "revised": 0.977293340128806,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2024 Q2",
      "cutoff": "2024-06-30",
      "actual": 2.8401,
      "history": 99,
      "history_end": "2023 Q4",
      "ar": 2.5487381296981244,
      "bridge": 2.631209395501338,
      "revised": 3.1417229090616203,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2024 Q3",
      "cutoff": "2024-09-30",
      "actual": 2.8248,
      "history": 100,
      "history_end": "2024 Q1",
      "ar": 2.1967285684154763,
      "bridge": 2.401959310968212,
      "revised": 1.8883904675040966,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2024 Q4",
      "cutoff": "2024-12-31",
      "actual": 2.2512,
      "history": 101,
      "history_end": "2024 Q2",
      "ar": 2.2235949538723583,
      "bridge": 1.4404040631580064,
      "revised": 1.258253590277974,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2025 Q1",
      "cutoff": "2025-03-31",
      "actual": -0.275,
      "history": 102,
      "history_end": "2024 Q3",
      "ar": 2.329256708091565,
      "bridge": 3.0179218988782837,
      "revised": 2.796417788640718,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    },
    {
      "quarter": "2025 Q2",
      "cutoff": "2025-06-30",
      "actual": 2.9688,
      "history": 103,
      "history_end": "2024 Q4",
      "ar": 2.8563861962781347,
      "bridge": 2.2408276301828294,
      "revised": 2.534908976119031,
      "coverage": [
        1,
        2,
        2,
        2
      ]
    }
  ]
};
