window.SFO_RESULTS = {
  "calibration": {
    "local": [
      {
        "high": 0.1,
        "low": 0,
        "n": 10560,
        "observed": 0.10265151515151515,
        "predicted": 0.06473730665247843
      },
      {
        "high": 0.2,
        "low": 0.1,
        "n": 10696,
        "observed": 0.24822363500373973,
        "predicted": 0.14292233328509585
      },
      {
        "high": 0.3,
        "low": 0.2,
        "n": 5007,
        "observed": 0.38286399041342123,
        "predicted": 0.24303593225956213
      },
      {
        "high": 0.4,
        "low": 0.3,
        "n": 1788,
        "observed": 0.4457494407158837,
        "predicted": 0.33999693843513384
      },
      {
        "high": 1,
        "low": 0.4,
        "n": 1068,
        "observed": 0.5617977528089888,
        "predicted": 0.5122289971202597
      }
    ],
    "regional": [
      {
        "high": 0.1,
        "low": 0,
        "n": 20186,
        "observed": 0.20984840978896266,
        "predicted": 0.03431291992948829
      },
      {
        "high": 0.2,
        "low": 0.1,
        "n": 4640,
        "observed": 0.22025862068965518,
        "predicted": 0.14355415491036427
      },
      {
        "high": 0.3,
        "low": 0.2,
        "n": 2430,
        "observed": 0.3551440329218107,
        "predicted": 0.2442282266684129
      },
      {
        "high": 0.4,
        "low": 0.3,
        "n": 987,
        "observed": 0.47011144883485306,
        "predicted": 0.3405092985305565
      },
      {
        "high": 1,
        "low": 0.4,
        "n": 876,
        "observed": 0.5342465753424658,
        "predicted": 0.5194124079335287
      }
    ],
    "schedule": [
      {
        "high": 0.1,
        "low": 0,
        "n": 9523,
        "observed": 0.12559067520739262,
        "predicted": 0.06885546155169309
      },
      {
        "high": 0.2,
        "low": 0.1,
        "n": 11854,
        "observed": 0.23713514425510376,
        "predicted": 0.14155746161773958
      },
      {
        "high": 0.3,
        "low": 0.2,
        "n": 5857,
        "observed": 0.3853508622161516,
        "predicted": 0.24424584745625633
      },
      {
        "high": 0.4,
        "low": 0.3,
        "n": 1771,
        "observed": 0.42179559570863917,
        "predicted": 0.3319305185540491
      },
      {
        "high": 1,
        "low": 0.4,
        "n": 114,
        "observed": 0.3684210526315789,
        "predicted": 0.4203036504931488
      }
    ]
  },
  "changeIntervals": {
    "local": [
      -0.010819629156496797,
      -0.002683454495593834
    ],
    "regional": [
      0.011885558947827097,
      0.041098161366850745
    ]
  },
  "closure": "2024-01-18",
  "cohorts": {
    "all": {
      "events": 7053,
      "models": {
        "local": {
          "averagePrecision": 0.41982489731305234,
          "brier": 0.174278293236997,
          "logLoss": 0.5302153529538322,
          "meanRisk": 0.1574291439519778
        },
        "regional": {
          "averagePrecision": 0.3456895151786568,
          "brier": 0.20086588009889794,
          "logLoss": 0.7181401703697763,
          "meanRisk": 0.09420977431520362
        },
        "schedule": {
          "averagePrecision": 0.3635229764450674,
          "brier": 0.18107619756633345,
          "logLoss": 0.5512864449785769,
          "meanRisk": 0.151105608140396
        }
      },
      "n": 29119
    },
    "before": {
      "events": 843,
      "models": {
        "local": {
          "averagePrecision": 0.2934387379669155,
          "brier": 0.1325555886975457,
          "logLoss": 0.4233428476831192,
          "meanRisk": 0.14461177491914778
        },
        "regional": {
          "averagePrecision": 0.31741295306180534,
          "brier": 0.1310747578136618,
          "logLoss": 0.4186940583539974,
          "meanRisk": 0.13339022875879372
        },
        "schedule": {
          "averagePrecision": 0.28346065743571947,
          "brier": 0.13352423452757958,
          "logLoss": 0.42828324558579345,
          "meanRisk": 0.16861528412109641
        }
      },
      "n": 4968
    },
    "closure": {
      "events": 6210,
      "models": {
        "local": {
          "averagePrecision": 0.43908200513618995,
          "brier": 0.18286089421219445,
          "logLoss": 0.5521996437154942,
          "meanRisk": 0.16006575069104037
        },
        "regional": {
          "averagePrecision": 0.3659350242388606,
          "brier": 0.21522231649958748,
          "logLoss": 0.779737962779796,
          "meanRisk": 0.08615012884811094
        },
        "schedule": {
          "averagePrecision": 0.3914944193561175,
          "brier": 0.1908579106372841,
          "logLoss": 0.5765889125610103,
          "meanRisk": 0.1475037667975067
        }
      },
      "n": 24151
    }
  },
  "splits": {
    "2022": {
      "HAF_matched": 28150,
      "OAK_matched": 28437,
      "SFO_matched": 28480,
      "buoy_matched": 28480,
      "cancelled_or_unknown": 750,
      "edge_day": 664,
      "scheduled_departures": 29894,
      "scored": 28480
    },
    "2023": {
      "HAF_matched": 29598,
      "OAK_matched": 29947,
      "SFO_matched": 29947,
      "buoy_matched": 29947,
      "cancelled_or_unknown": 600,
      "edge_day": 699,
      "scheduled_departures": 31246,
      "scored": 29947
    },
    "2024": {
      "HAF_matched": 28699,
      "OAK_matched": 29094,
      "SFO_matched": 29119,
      "buoy_matched": 25891,
      "cancelled_or_unknown": 842,
      "edge_day": 698,
      "scheduled_departures": 30659,
      "scored": 29119
    }
  },
  "testEnd": "2024-03-30",
  "testStart": "2024-01-02",
  "validation": {
    "local": {
      "brierByPenalty": {
        "0.002": 0.1640790326475012,
        "0.01": 0.16587274168409047,
        "0.05": 0.17082716567199227
      },
      "penalty": 0.002
    },
    "regional": {
      "brierByPenalty": {
        "0.002": 0.15965599733846847,
        "0.01": 0.15950251167744842,
        "0.05": 0.1619456374590875
      },
      "penalty": 0.01
    },
    "schedule": {
      "brierByPenalty": {
        "0.002": 0.1739634086421078,
        "0.01": 0.17417359639325325,
        "0.05": 0.17546539860868268
      },
      "penalty": 0.002
    }
  },
  "weekCount": 13,
  "weekly": [
    {
      "events": 480,
      "models": {
        "local": {
          "averagePrecision": 0.36972204680744436,
          "brier": 0.1747276266865036,
          "logLoss": 0.5321133069937011,
          "meanRisk": 0.14582128976109165
        },
        "regional": {
          "averagePrecision": 0.4090796492541119,
          "brier": 0.17294065739851283,
          "logLoss": 0.5283768774966733,
          "meanRisk": 0.13528945370660767
        },
        "schedule": {
          "averagePrecision": 0.3447264272305859,
          "brier": 0.17419309233671132,
          "logLoss": 0.5303769544756431,
          "meanRisk": 0.17364770392999213
        }
      },
      "n": 2056,
      "week": "2024-01-01"
    },
    {
      "events": 294,
      "models": {
        "local": {
          "averagePrecision": 0.27937044903012825,
          "brier": 0.11317960383241966,
          "logLoss": 0.3713036855543063,
          "meanRisk": 0.14780617198036847
        },
        "regional": {
          "averagePrecision": 0.2907401226137111,
          "brier": 0.11188456484657971,
          "logLoss": 0.3653642852256013,
          "meanRisk": 0.13397664166880824
        },
        "schedule": {
          "averagePrecision": 0.2871230185145732,
          "brier": 0.11339207053327982,
          "logLoss": 0.37607123793200326,
          "meanRisk": 0.16366322914290876
        }
      },
      "n": 2056,
      "week": "2024-01-08"
    },
    {
      "events": 511,
      "models": {
        "local": {
          "averagePrecision": 0.47505369737240044,
          "brier": 0.17127993760085325,
          "logLoss": 0.5180403357398412,
          "meanRisk": 0.16195441214986184
        },
        "regional": {
          "averagePrecision": 0.5392304819618722,
          "brier": 0.1545308775903044,
          "logLoss": 0.4714210840242825,
          "meanRisk": 0.2020806951361188
        },
        "schedule": {
          "averagePrecision": 0.35998435766245046,
          "brier": 0.183284671524036,
          "logLoss": 0.5564778671087551,
          "meanRisk": 0.1635163974079024
        }
      },
      "n": 2071,
      "week": "2024-01-15"
    },
    {
      "events": 412,
      "models": {
        "local": {
          "averagePrecision": 0.355141321042924,
          "brier": 0.14688691752329885,
          "logLoss": 0.45958171682235344,
          "meanRisk": 0.14784388560344
        },
        "regional": {
          "averagePrecision": 0.3364509059012027,
          "brier": 0.15001299364765386,
          "logLoss": 0.4704352137325996,
          "meanRisk": 0.1398573344507215
        },
        "schedule": {
          "averagePrecision": 0.33149377837028576,
          "brier": 0.14614239644480326,
          "logLoss": 0.45546286217788307,
          "meanRisk": 0.16432983186593214
        }
      },
      "n": 2102,
      "week": "2024-01-22"
    },
    {
      "events": 520,
      "models": {
        "local": {
          "averagePrecision": 0.45975350485950073,
          "brier": 0.16681274365298404,
          "logLoss": 0.5041133179068624,
          "meanRisk": 0.20295727577367506
        },
        "regional": {
          "averagePrecision": 0.43196699032358304,
          "brier": 0.16652754999646738,
          "logLoss": 0.5034851492446065,
          "meanRisk": 0.24884052467895668
        },
        "schedule": {
          "averagePrecision": 0.35708828370435214,
          "brier": 0.1840903315121169,
          "logLoss": 0.5614581006080325,
          "meanRisk": 0.15341631489296909
        }
      },
      "n": 2109,
      "week": "2024-01-29"
    },
    {
      "events": 533,
      "models": {
        "local": {
          "averagePrecision": 0.4899412720233246,
          "brier": 0.1693646165026513,
          "logLoss": 0.5183506217562359,
          "meanRisk": 0.14206639781083816
        },
        "regional": {
          "averagePrecision": 0.4813005664348938,
          "brier": 0.19821474750278725,
          "logLoss": 0.7467895727865447,
          "meanRisk": 0.05763694294788412
        },
        "schedule": {
          "averagePrecision": 0.4144613120997398,
          "brier": 0.17728309496382505,
          "logLoss": 0.5376835394422299,
          "meanRisk": 0.1382826897656122
        }
      },
      "n": 2213,
      "week": "2024-02-05"
    },
    {
      "events": 632,
      "models": {
        "local": {
          "averagePrecision": 0.44219177206973703,
          "brier": 0.19123299485761416,
          "logLoss": 0.5675666232534203,
          "meanRisk": 0.16888429464243032
        },
        "regional": {
          "averagePrecision": 0.46550577306878616,
          "brier": 0.25678821673344726,
          "logLoss": 0.993717696452676,
          "meanRisk": 0.02353331002879714
        },
        "schedule": {
          "averagePrecision": 0.4385891866653022,
          "brier": 0.2028008675117068,
          "logLoss": 0.6084554969780283,
          "meanRisk": 0.13681718527485306
        }
      },
      "n": 2309,
      "week": "2024-02-12"
    },
    {
      "events": 678,
      "models": {
        "local": {
          "averagePrecision": 0.4925151639372268,
          "brier": 0.19249732122423574,
          "logLoss": 0.577115764637889,
          "meanRisk": 0.17329433558341142
        },
        "regional": {
          "averagePrecision": 0.4506283832758109,
          "brier": 0.26156704476948756,
          "logLoss": 1.0050913773406365,
          "meanRisk": 0.02754703756305764
        },
        "schedule": {
          "averagePrecision": 0.4437081995711176,
          "brier": 0.2076962226830463,
          "logLoss": 0.6190708527906232,
          "meanRisk": 0.13817945985742686
        }
      },
      "n": 2407,
      "week": "2024-02-19"
    },
    {
      "events": 720,
      "models": {
        "local": {
          "averagePrecision": 0.4893798881969747,
          "brier": 0.2070115189117714,
          "logLoss": 0.6077969064385924,
          "meanRisk": 0.1814083546556463
        },
        "regional": {
          "averagePrecision": 0.48305167890756745,
          "brier": 0.21478000148588097,
          "logLoss": 0.6343235143331012,
          "meanRisk": 0.169269126799853
        },
        "schedule": {
          "averagePrecision": 0.45820883820779795,
          "brier": 0.22587875098936325,
          "logLoss": 0.6705167743608879,
          "meanRisk": 0.14508575363546802
        }
      },
      "n": 2342,
      "week": "2024-02-26"
    },
    {
      "events": 597,
      "models": {
        "local": {
          "averagePrecision": 0.3953079289356148,
          "brier": 0.18604465586585897,
          "logLoss": 0.5639269256278959,
          "meanRisk": 0.1340473316013028
        },
        "regional": {
          "averagePrecision": 0.30829143005410853,
          "brier": 0.22633002127883725,
          "logLoss": 0.8642442967790072,
          "meanRisk": 0.04428218303434322
        },
        "schedule": {
          "averagePrecision": 0.3957915858068425,
          "brier": 0.18268248245128754,
          "logLoss": 0.5530449773967603,
          "meanRisk": 0.14818742298156062
        }
      },
      "n": 2422,
      "week": "2024-03-04"
    },
    {
      "events": 473,
      "models": {
        "local": {
          "averagePrecision": 0.34615927447757194,
          "brier": 0.14944966530604042,
          "logLoss": 0.4726870005506627,
          "meanRisk": 0.13041781428765153
        },
        "regional": {
          "averagePrecision": 0.29818434440279135,
          "brier": 0.17682795537699156,
          "logLoss": 0.6538248205393258,
          "meanRisk": 0.03514350503356143
        },
        "schedule": {
          "averagePrecision": 0.29821215411896373,
          "brier": 0.14970811737236198,
          "logLoss": 0.4706669090424936,
          "meanRisk": 0.14714713695796217
        }
      },
      "n": 2454,
      "week": "2024-03-11"
    },
    {
      "events": 637,
      "models": {
        "local": {
          "averagePrecision": 0.40315969134976004,
          "brier": 0.19311325916562672,
          "logLoss": 0.5862644861931411,
          "meanRisk": 0.14371401755981733
        },
        "regional": {
          "averagePrecision": 0.3825613582624927,
          "brier": 0.24090266853339326,
          "logLoss": 0.9439875910531037,
          "meanRisk": 0.027668622349144075
        },
        "schedule": {
          "averagePrecision": 0.35216826919079997,
          "brier": 0.1966145686017467,
          "logLoss": 0.5973140734287953,
          "meanRisk": 0.14815118377513276
        }
      },
      "n": 2471,
      "week": "2024-03-18"
    },
    {
      "events": 566,
      "models": {
        "local": {
          "averagePrecision": 0.4122679011558823,
          "brier": 0.19389265190347665,
          "logLoss": 0.586224260291382,
          "meanRisk": 0.17091549779858176
        },
        "regional": {
          "averagePrecision": 0.42278728702657264,
          "brier": 0.2540522381132781,
          "logLoss": 1.0273917850005037,
          "meanRisk": 0.021786267933721782
        },
        "schedule": {
          "averagePrecision": 0.40407015302960136,
          "brier": 0.19993331479007315,
          "logLoss": 0.6025452897307273,
          "meanRisk": 0.15116482938420528
        }
      },
      "n": 2107,
      "week": "2024-03-25"
    }
  ]
};
