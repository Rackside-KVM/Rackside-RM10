include $(sort $(wildcard $(BR2_EXTERNAL_RM10_PATH)/package/*/*.mk))

# Python: configure cannot run its sem_getvalue test when cross-compiling and assumes it broken, so
# multiprocessing.Queue.qsize() raises NotImplementedError (kvmd uses it). glibc's sem_getvalue works.
PYTHON3_CONF_ENV += ac_cv_broken_sem_getvalue=no
